// Runtime permissions, asked for by whatever needs them: the activity does the asking.
package triangulate.zui.model

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat

object Permissions {
    val bluetooth = arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
    val microphone = arrayOf(Manifest.permission.RECORD_AUDIO)

    /** Set by MainActivity: shows the system's prompt, then says whether all were granted. */
    var asker: ((Array<String>, (Boolean) -> Unit) -> Unit)? = null

    fun granted(context: Context, perms: Array<String>) = perms.all {
        ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
    }

    /** Runs `then` with whether the app has them, asking first if it doesn't yet. */
    fun ensure(context: Context, perms: Array<String>, then: (Boolean) -> Unit) {
        if (granted(context, perms)) return then(true)
        val ask = asker ?: return then(false)
        ask(perms, then)
    }
}
