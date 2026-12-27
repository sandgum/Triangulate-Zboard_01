// Which speaker the phone plays through, for the board to work out whose music it has
// (PhoneAudio.swift).
package triangulate.zui.model

import android.annotation.SuppressLint
import android.bluetooth.BluetoothA2dp
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.SharedPreferences
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import kotlin.random.Random
import kotlin.random.nextUInt

/**
 * The board has two Bluetooth connections: Z_UI's, which controls it, and the one that brings the
 * music, which any phone or computer can hold. Neither says which device the other one is. But the
 * phone knows the address of the speaker it's connected to, so Z_UI passes that on.
 */
@SuppressLint("MissingPermission") // asked for in `speaker`
class PhoneAudio(private val app: Context, private val onChange: () -> Unit) {
    private var a2dp: BluetoothProfile? = null
    private var started = false

    /** Call once Bluetooth may be used. */
    fun start() {
        if (started || !Permissions.granted(app, Permissions.bluetooth)) return
        val adapter = app.getSystemService(BluetoothManager::class.java)?.adapter ?: return
        started = true
        adapter.getProfileProxy(app, object : BluetoothProfile.ServiceListener {
            override fun onServiceConnected(profile: Int, proxy: BluetoothProfile) {
                a2dp = proxy
                onChange()
            }

            override fun onServiceDisconnected(profile: Int) {
                a2dp = null
            }
        }, BluetoothProfile.A2DP)
        // Exported, since Android's Bluetooth is an app of its own.
        ContextCompat.registerReceiver(app, object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) = onChange()
        }, IntentFilter(BluetoothA2dp.ACTION_CONNECTION_STATE_CHANGED), ContextCompat.RECEIVER_EXPORTED)
    }

    /** The address of the speaker, as "ac:bf:71:00:11:22", or "". With several, the one called `name`. */
    fun speaker(name: String): String {
        if (!Permissions.granted(app, Permissions.bluetooth)) return ""
        val connected = try {
            a2dp?.connectedDevices.orEmpty()
        } catch (_: SecurityException) {
            return ""
        }
        val one = connected.firstOrNull { it.name == name } ?: connected.firstOrNull()
        return one?.address?.lowercase().orEmpty()
    }

    companion object {
        /**
         * Eight hexadecimal digits that this copy of the app made up for itself. They say nothing
         * about the phone or its user; the board only needs to know Z_UI again.
         */
        fun id(prefs: SharedPreferences): String = prefs.getString("appID", null)
            ?: "%08x".format(Random.nextUInt(1u, UInt.MAX_VALUE).toLong()).also { prefs.edit { putString("appID", it) } }
    }
}
