// Talks to the ESP32 on the board over Bluetooth LE (BLEBoardLink.swift). Protocol: BLE_PROTOCOL.md.
package triangulate.zui.link

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.BluetoothStatusCodes
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import androidx.core.content.ContextCompat
import triangulate.zui.model.BoardCommand
import triangulate.zui.model.BoardPatch
import java.util.UUID
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest

data class DiscoveredBoard(val id: String, val name: String, val rssi: Int)

object ZboardGATT {
    val service: UUID = UUID.fromString("5A0B0001-7A1D-4C3B-9E21-0B0A2D5E0001")
    /** Notify + read: JSON state patches from the board. */
    val state: UUID = UUID.fromString("5A0B0002-7A1D-4C3B-9E21-0B0A2D5E0001")
    /** Write: JSON commands to the board. */
    val command: UUID = UUID.fromString("5A0B0003-7A1D-4C3B-9E21-0B0A2D5E0001")
    val update: UUID = UUID.fromString("5A0B0004-7A1D-4C3B-9E21-0B0A2D5E0001")
    /** The Client Characteristic Configuration descriptor, for notifications. */
    val cccd: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
}

@SuppressLint("MissingPermission")  // Every call is behind hasPermission().
class BleBoardLink(private val context: Context) : BoardLink {
    sealed interface Event {
        data class Unavailable(val why: String) : Event
        data object Ready : Event
        data class Scanning(val on: Boolean) : Event
        data class Connected(val id: String, val name: String) : Event
        data object Disconnected : Event
        data object Failed : Event
    }

    override var onPatch: ((BoardPatch) -> Unit)? = null
    var onDiscover: ((DiscoveredBoard) -> Unit)? = null
    var onEvent: ((Event) -> Unit)? = null

    private val main = Handler(Looper.getMainLooper())
    private val adapter: BluetoothAdapter? get() = context.getSystemService(BluetoothManager::class.java)?.adapter
    private var gatt: BluetoothGatt? = null
    private var linked = false
    private var commandChar: BluetoothGattCharacteristic? = null
    private var wantsScan = false
    private var scanning = false
    private var wantsConnect: String? = null
    private var connectAuto = false
    private var buffer = ByteArray(0)
    private var mtu = 23
    var onUpdate: ((String, Boolean) -> Unit)? = null
    private var image: ByteArray? = null
    private var offset = 0
    private var finishing = false
    private val timeout = Runnable {
        if (image != null) {
            endUpdate("Transfer timed out. Reconnect to retry.")
            gatt?.disconnect()
        }
    }

    fun update(bytes: ByteArray) {
        if (image != null) return
        if (!linked || mtu < 40 || gatt?.getService(ZboardGATT.service)?.getCharacteristic(ZboardGATT.update) == null) {
            endUpdate("Firmware update unavailable on this connection.")
            return
        }
        image = bytes
        offset = 0
        finishing = false
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        frame(ByteBuffer.allocate(37).order(ByteOrder.LITTLE_ENDIAN).put(1).putInt(bytes.size).put(digest).array())
    }

    private fun frame(data: ByteArray) {
        val g = gatt ?: return endUpdate("Disconnected")
        val c = g.getService(ZboardGATT.service)?.getCharacteristic(ZboardGATT.update)
            ?: return endUpdate("Update service unavailable")
        main.removeCallbacks(timeout)
        main.postDelayed(timeout, 35_000)
        enqueue {
            val ok = write(g, c, data, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT)
            if (!ok) endUpdate("Unable to write. Reconnect to retry.")
            ok
        }
    }

    // Exactly one outstanding write. Offset advances only along this ACK chain.
    private fun acknowledged(status: Int) {
        val bytes = image ?: return
        when {
            status != BluetoothGatt.GATT_SUCCESS -> endUpdate("Update rejected. Check the file and hold both buttons again.")
            finishing -> endUpdate("Image accepted. Reconnect after restart.")
            offset == bytes.size -> {
                finishing = true
                onUpdate?.invoke("Verifying firmware…", true)
                frame(byteArrayOf(3))
            }
            else -> {
                val n = minOf(mtu - 8, 507, bytes.size - offset)
                val packet = ByteBuffer.allocate(5 + n).order(ByteOrder.LITTLE_ENDIAN)
                    .put(2).putInt(offset).put(bytes, offset, n)
                onUpdate?.invoke("Updating · ${offset * 100 / bytes.size}%", true)
                offset += n
                frame(packet.array())
            }
        }
    }

    private fun endUpdate(message: String) {
        main.removeCallbacks(timeout)
        image = null
        onUpdate?.invoke(message, false)
    }
    /** Android runs one GATT operation at a time: each waits for the last one's callback. */
    private val ops = ArrayDeque<() -> Boolean>()
    private var busy = false
    private var watching = false

    private val adapterState = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.getIntExtra(BluetoothAdapter.EXTRA_STATE, BluetoothAdapter.ERROR)) {
                BluetoothAdapter.STATE_ON -> poweredOn()
                BluetoothAdapter.STATE_OFF -> {
                    scanning = false
                    onEvent?.invoke(Event.Unavailable("Bluetooth is off"))
                }
            }
        }
    }

    private fun hasPermission(p: String) =
        ContextCompat.checkSelfPermission(context, p) == PackageManager.PERMISSION_GRANTED

    /** Starts following the adapter, and says where it stands now. */
    private fun ensureWatching(): Boolean {
        if (!watching) {
            watching = true
            ContextCompat.registerReceiver(
                context, adapterState, IntentFilter(BluetoothAdapter.ACTION_STATE_CHANGED),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
        }
        val a = adapter
        when {
            a == null -> onEvent?.invoke(Event.Unavailable("Bluetooth isn't available on this device"))
            !hasPermission(Manifest.permission.BLUETOOTH_CONNECT) ->
                onEvent?.invoke(Event.Unavailable("Bluetooth permission is off in Settings"))
            !a.isEnabled -> onEvent?.invoke(Event.Unavailable("Bluetooth is off"))
            else -> {
                onEvent?.invoke(Event.Ready)
                return true
            }
        }
        return false
    }

    private fun poweredOn() {
        onEvent?.invoke(Event.Ready)
        if (wantsScan) startScan()
        wantsConnect?.let { connectNow(it) }
    }

    fun startScan() {
        wantsScan = true
        if (!ensureWatching()) return
        if (!hasPermission(Manifest.permission.BLUETOOTH_SCAN)) {
            onEvent?.invoke(Event.Unavailable("Bluetooth permission is off in Settings"))
            return
        }
        val scanner = adapter?.bluetoothLeScanner ?: return
        if (scanning) scanner.stopScan(scanCallback)
        val filter = ScanFilter.Builder().setServiceUuid(ParcelUuid(ZboardGATT.service)).build()
        val settings = ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build()
        scanner.startScan(listOf(filter), settings, scanCallback)
        scanning = true
        onEvent?.invoke(Event.Scanning(true))
    }

    fun stopScan() {
        wantsScan = false
        if (scanning && hasPermission(Manifest.permission.BLUETOOTH_SCAN)) {
            adapter?.bluetoothLeScanner?.stopScan(scanCallback)
        }
        scanning = false
        onEvent?.invoke(Event.Scanning(false))
    }

    /** `auto`: wait for the board to come in range, however long (the remembered board). */
    fun connect(id: String, auto: Boolean = false) {
        wantsConnect = id
        connectAuto = auto
        if (ensureWatching()) connectNow(id)
    }

    private fun connectNow(id: String) {
        val a = adapter
        if (a == null || !BluetoothAdapter.checkBluetoothAddress(id)) {
            wantsConnect = null
            onEvent?.invoke(Event.Failed)
            return
        }
        wantsConnect = null
        stopScan()
        closeGatt()
        linked = false
        buffer = ByteArray(0)
        mtu = 23
        gatt = a.getRemoteDevice(id).connectGatt(context, connectAuto, callback, BluetoothDevice.TRANSPORT_LE)
    }

    fun disconnect() {
        wantsConnect = null
        gatt?.disconnect()
        closeGatt()
    }

    override fun stop() = disconnect()

    private fun closeGatt() {
        if (image != null) endUpdate("Update interrupted. Reconnect to retry.")
        gatt?.close()
        gatt = null
        commandChar = null
        linked = false
        ops.clear()
        busy = false
    }

    override fun send(command: BoardCommand) {
        if (image != null) return
        val g = gatt ?: return
        val c = commandChar ?: return
        if (!linked) return
        val data = (command.json() + "\n").toByteArray(Charsets.UTF_8)
        val noResponse = c.properties and BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE != 0
        val type = if (noResponse) BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
        else BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
        // Split to the negotiated ATT size; the board reassembles up to the newline.
        val chunk = maxOf(20, mtu - 3)
        var start = 0
        while (start < data.size) {
            val end = minOf(data.size, start + chunk)
            val part = data.copyOfRange(start, end)
            enqueue { write(g, c, part, type) }
            start = end
        }
    }

    @Suppress("DEPRECATION")
    private fun write(g: BluetoothGatt, c: BluetoothGattCharacteristic, bytes: ByteArray, type: Int): Boolean =
        if (Build.VERSION.SDK_INT >= 33) {
            g.writeCharacteristic(c, bytes, type) == BluetoothStatusCodes.SUCCESS
        } else {
            c.writeType = type
            c.value = bytes
            g.writeCharacteristic(c)
        }

    @Suppress("DEPRECATION")
    private fun subscribe(g: BluetoothGatt, c: BluetoothGattCharacteristic): Boolean {
        g.setCharacteristicNotification(c, true)
        val d = c.getDescriptor(ZboardGATT.cccd) ?: return false
        val on = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
        return if (Build.VERSION.SDK_INT >= 33) {
            g.writeDescriptor(d, on) == BluetoothStatusCodes.SUCCESS
        } else {
            d.value = on
            g.writeDescriptor(d)
        }
    }

    // MARK: The operation queue

    private fun enqueue(op: () -> Boolean) {
        ops.addLast(op)
        if (!busy) next()
    }

    private fun next() {
        busy = false
        while (ops.isNotEmpty()) {
            val op = ops.removeFirst()
            if (op()) {
                busy = true
                return
            }
        }
    }

    // MARK: Handlers, on the main thread

    private fun found(g: BluetoothGatt) {
        if (g != gatt) return
        val service = g.getService(ZboardGATT.service)
        if (service == null) {
            onEvent?.invoke(Event.Failed)
            disconnect()
            return
        }
        val stateChar = service.getCharacteristic(ZboardGATT.state)
        commandChar = service.getCharacteristic(ZboardGATT.command)
        if (stateChar != null) {
            enqueue { subscribe(g, stateChar) }
            enqueue { g.readCharacteristic(stateChar) }
        }
        if (commandChar != null) {
            linked = true
            onEvent?.invoke(Event.Connected(g.device.address, g.device.name ?: "Zboard_01"))
            send(BoardCommand.Sync)
        }
    }

    private fun received(data: ByteArray) {
        buffer += data
        // Newline-delimited JSON; a notification holding one whole object also works.
        while (true) {
            val nl = buffer.indexOf(0x0A)
            if (nl < 0) break
            val line = buffer.copyOfRange(0, nl)
            buffer = buffer.copyOfRange(nl + 1, buffer.size)
            decode(line)
        }
        if (buffer.isNotEmpty()) {
            BoardPatch.parse(String(buffer, Charsets.UTF_8))?.let {
                buffer = ByteArray(0)
                onPatch?.invoke(it)
            }
        }
        if (buffer.size > 4096) buffer = ByteArray(0)
    }

    private fun decode(line: ByteArray) {
        if (line.isEmpty()) return
        BoardPatch.parse(String(line, Charsets.UTF_8))?.let { onPatch?.invoke(it) }
    }

    private fun lost(g: BluetoothGatt, wasLinked: Boolean) {
        if (g != gatt) return
        closeGatt()
        onEvent?.invoke(if (wasLinked) Event.Disconnected else Event.Failed)
    }

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val name = result.scanRecord?.deviceName ?: result.device.name ?: "Zboard_01"
            val board = DiscoveredBoard(result.device.address, name, result.rssi)
            main.post { onDiscover?.invoke(board) }
        }

        override fun onScanFailed(errorCode: Int) {
            main.post {
                scanning = false
                onEvent?.invoke(Event.Scanning(false))
            }
        }
    }

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            main.post {
                if (g != gatt) return@post
                when (newState) {
                    BluetoothProfile.STATE_CONNECTED -> {
                        // A large MTU first (iOS asks for 185 or more), then the service.
                        if (!g.requestMtu(247)) g.discoverServices()
                    }
                    BluetoothProfile.STATE_DISCONNECTED -> lost(g, linked)
                }
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) {
            main.post {
                if (g != gatt) return@post
                if (status == BluetoothGatt.GATT_SUCCESS) this@BleBoardLink.mtu = mtu
                g.discoverServices()
            }
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            main.post { found(g) }
        }

        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) {
            main.post { if (g == gatt) next() }
        }

        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            main.post {
                if (g != gatt) return@post
                if (c.uuid == ZboardGATT.update) acknowledged(status)
                next()
            }
        }

        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray, status: Int) {
            main.post {
                if (g != gatt) return@post
                if (status == BluetoothGatt.GATT_SUCCESS) received(value)
                next()
            }
        }

        @Deprecated("Before Android 13")
        @Suppress("DEPRECATION")
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            if (Build.VERSION.SDK_INT >= 33) return
            val value = c.value ?: ByteArray(0)
            main.post {
                if (g != gatt) return@post
                if (status == BluetoothGatt.GATT_SUCCESS) received(value)
                next()
            }
        }

        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            main.post { if (g == gatt) received(value) }
        }

        @Deprecated("Before Android 13")
        @Suppress("DEPRECATION")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            if (Build.VERSION.SDK_INT >= 33) return
            val value = c.value ?: return
            main.post { if (g == gatt) received(value) }
        }
    }
}

private fun ByteArray.indexOf(b: Int): Int {
    for (i in indices) if (this[i].toInt() == b) return i
    return -1
}
