// Captures the phone's built-in microphone for a room measurement (MicRecorder.swift).
package triangulate.zui.model

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder

/**
 * Records the built-in microphone into memory. A thread of its own reads it, so the samples
 * sit behind a lock.
 */
class MicRecorder(private val context: Context) {
    private var record: AudioRecord? = null
    private var reader: Thread? = null
    private val lock = Any()
    private var samples = FloatArray(1 shl 20)
    private var size = 0
    @Volatile private var running = false

    /** Rate the microphone is actually delivering, known once started. */
    var sampleRate = 48_000.0
        private set

    class Failure(message: String) : Exception(message)

    @SuppressLint("MissingPermission")  // RoomCalibration asks for it first.
    fun start() {
        val audio = context.getSystemService(AudioManager::class.java)
        // The unprocessed source turns off the gain control, noise suppression and voice EQ that
        // Android otherwise applies — all of which would be "corrected" into the speaker as if
        // they were its response. Voice recognition is the next most untouched one.
        val unprocessed = audio?.getProperty(AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED) == "true"
        val source = if (unprocessed) MediaRecorder.AudioSource.UNPROCESSED else MediaRecorder.AudioSource.VOICE_RECOGNITION
        val rate = 48_000
        val format = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
            .setSampleRate(rate)
            .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
            .build()
        val minBuffer = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_FLOAT)
        if (minBuffer <= 0) throw Failure("Android did not provide a usable microphone.")
        val r = try {
            AudioRecord.Builder()
                .setAudioSource(source)
                .setAudioFormat(format)
                .setBufferSizeInBytes(maxOf(minBuffer, 4096 * 4) * 2)
                .build()
        } catch (e: Exception) {
            throw Failure("Android did not provide a usable microphone.")
        }
        if (r.state != AudioRecord.STATE_INITIALIZED) {
            r.release()
            throw Failure("Android did not provide a usable microphone.")
        }
        // Headphones or a headset would otherwise supply the microphone.
        audio?.getDevices(AudioManager.GET_DEVICES_INPUTS)
            ?.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_MIC }
            ?.let { r.setPreferredDevice(it) }
        sampleRate = r.sampleRate.toDouble()
        reset()

        try {
            r.startRecording()
        } catch (e: Exception) {
            r.release()
            throw e
        }
        record = r
        running = true
        reader = Thread({
            val chunk = FloatArray(4096)
            while (running) {
                val n = r.read(chunk, 0, chunk.size, AudioRecord.READ_BLOCKING)
                if (n <= 0) continue
                synchronized(lock) {
                    if (size + n > samples.size) samples = samples.copyOf(maxOf(samples.size * 2, size + n))
                    System.arraycopy(chunk, 0, samples, size, n)
                    size += n
                }
            }
        }, "MicRecorder").also { it.start() }
    }

    fun stop() {
        if (!running) return
        running = false
        record?.let {
            try {
                it.stop()
            } catch (_: Exception) {
            }
        }
        reader?.join(500)
        reader = null
        record?.release()
        record = null
    }

    /** Drop what has been captured so far and keep recording. */
    fun reset() {
        synchronized(lock) { size = 0 }
    }

    val count: Int get() = synchronized(lock) { size }

    fun snapshot(): FloatArray = synchronized(lock) { samples.copyOf(size) }
}
