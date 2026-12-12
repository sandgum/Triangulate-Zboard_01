// The app's haptics: the wheel's clicks and every other tap's feel, played the moment each
// happens, so none are merged (WheelHaptics and the .sensoryFeedback calls on iOS).
package triangulate.zui.design

import android.content.Context
import android.os.Build
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.compose.runtime.staticCompositionLocalOf

class Haptics(context: Context) {
    /** iOS's feedback kinds, each one Android effect. */
    enum class Kind {
        /** The wheel's clicks: options (rigid), EQ (soft 0.75), volume and LEDs (soft 0.5). */
        ClickHard, ClickMedium, ClickSoft,
        /** An end stop: one thud. */
        Bump,
        /** A key going down, and coming back up. */
        Press, Release,
        /** A finger catching a coasting wheel. */
        Catch,
        /** A view picked on the wheel's menu or the view bar. */
        Pick,
        /** A tap that chooses (a band, a row, a card swiped to). */
        Selection,
        /** A switch thrown: output, karaoke, a custom toggle or button. */
        Thunk,
        /** A drag's step: EQ gain, a slider. */
        Step,
        /** The card pulled into, or out of, its expanded mode. */
        Pull,
        /** A light press of a glass button. */
        Light,
        Success, Warning, Error,
    }

    private val vibrator: Vibrator? =
        context.getSystemService(VibratorManager::class.java)?.defaultVibrator

    private val primitives: Boolean = vibrator?.areAllPrimitivesSupported(
        VibrationEffect.Composition.PRIMITIVE_CLICK,
        VibrationEffect.Composition.PRIMITIVE_TICK,
        VibrationEffect.Composition.PRIMITIVE_THUD,
        VibrationEffect.Composition.PRIMITIVE_LOW_TICK,
    ) == true

    private val effects: Map<Kind, VibrationEffect> = Kind.entries.associateWith(::make)

    private fun one(primitive: Int, scale: Float): VibrationEffect =
        VibrationEffect.startComposition().addPrimitive(primitive, scale).compose()

    private fun make(kind: Kind): VibrationEffect {
        val c = VibrationEffect.Composition.PRIMITIVE_CLICK
        val t = VibrationEffect.Composition.PRIMITIVE_TICK
        val thud = VibrationEffect.Composition.PRIMITIVE_THUD
        val low = VibrationEffect.Composition.PRIMITIVE_LOW_TICK
        if (!primitives) {
            val predefined = when (kind) {
                Kind.ClickHard, Kind.Press, Kind.Pick, Kind.Thunk -> VibrationEffect.EFFECT_CLICK
                Kind.Bump, Kind.Warning, Kind.Error -> VibrationEffect.EFFECT_HEAVY_CLICK
                Kind.Success -> VibrationEffect.EFFECT_DOUBLE_CLICK
                else -> VibrationEffect.EFFECT_TICK
            }
            return VibrationEffect.createPredefined(predefined)
        }
        return when (kind) {
            Kind.ClickHard -> one(c, 1f)
            Kind.ClickMedium -> one(c, 0.6f)
            Kind.ClickSoft -> one(t, 0.85f)
            Kind.Bump -> one(thud, 1f)
            Kind.Press -> one(c, 0.85f)
            Kind.Release -> one(low, 0.6f)
            Kind.Catch -> one(t, 0.8f)
            Kind.Pick -> one(c, 0.85f)
            Kind.Selection -> one(t, 0.7f)
            Kind.Thunk -> one(c, 0.75f)
            Kind.Step -> one(t, 0.65f)
            Kind.Pull -> one(low, 1f)
            Kind.Light -> one(t, 0.6f)
            Kind.Success -> VibrationEffect.startComposition()
                .addPrimitive(c, 0.5f).addPrimitive(c, 1f, 90).compose()
            Kind.Warning -> VibrationEffect.startComposition()
                .addPrimitive(thud, 0.6f).addPrimitive(c, 0.8f, 120).compose()
            Kind.Error -> VibrationEffect.startComposition()
                .addPrimitive(thud, 0.8f).addPrimitive(thud, 0.8f, 80).addPrimitive(thud, 0.8f, 80).compose()
        }
    }

    fun play(kind: Kind) {
        val v = vibrator ?: return
        val effect = effects[kind] ?: return
        if (Build.VERSION.SDK_INT >= 33) {
            v.vibrate(effect, VibrationAttributes.createForUsage(VibrationAttributes.USAGE_TOUCH))
        } else {
            v.vibrate(effect)
        }
    }
}

val LocalHaptics = staticCompositionLocalOf<Haptics?> { null }
