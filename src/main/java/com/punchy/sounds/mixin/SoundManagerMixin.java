package com.punchy.sounds.mixin;

import com.punchy.sounds.SoundRouter;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.client.sound.SoundManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;

@Mixin(SoundManager.class)
public abstract class SoundManagerMixin {

    // SoundManager.play(SoundInstance) -> SoundSystem.PlayResult  (yarn 1.21.11)
    @ModifyVariable(
            method = "play(Lnet/minecraft/client/sound/SoundInstance;)Lnet/minecraft/client/sound/SoundSystem$PlayResult;",
            at = @At("HEAD"), argsOnly = true)
    private SoundInstance punchysounds$routeNow(SoundInstance original) {
        return SoundRouter.route(original);
    }

    // SoundManager.play(SoundInstance, int delay)  (âm ở xa, có độ trễ)
    @ModifyVariable(
            method = "play(Lnet/minecraft/client/sound/SoundInstance;I)V",
            at = @At("HEAD"), argsOnly = true)
    private SoundInstance punchysounds$routeDelayed(SoundInstance original) {
        return SoundRouter.route(original);
    }
}
