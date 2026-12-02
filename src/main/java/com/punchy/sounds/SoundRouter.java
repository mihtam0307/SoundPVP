package com.punchy.sounds;

import net.minecraft.client.MinecraftClient;
import net.minecraft.client.network.AbstractClientPlayerEntity;
import net.minecraft.client.network.ClientPlayerEntity;
import net.minecraft.client.sound.PositionedSoundInstance;
import net.minecraft.client.sound.SoundInstance;
import net.minecraft.client.world.ClientWorld;
import net.minecraft.item.ItemStack;
import net.minecraft.registry.Registries;
import net.minecraft.registry.RegistryKey;
import net.minecraft.sound.SoundEvent;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.random.Random;
import net.minecraft.world.LightType;
import net.minecraft.world.World;

/**
 * Đổi âm thanh vanilla (đánh nhau + đặt block) sang âm của mod,
 * chọn biến thể theo môi trường người chơi đang đứng.
 */
public final class SoundRouter {
    private SoundRouter() {}

    public enum Env {
        DEFAULT("default", 1.00f),
        CAVE("cave", 1.00f),
        UNDERWATER("underwater", 0.85f),
        NETHER("nether", 1.00f),
        END("end", 0.95f);

        final String suffix;
        final float volume;

        Env(String suffix, float volume) {
            this.suffix = suffix;
            this.volume = volume;
        }
    }

    /** Gọi từ mixin: trả về instance mới nếu cần thay, ngược lại trả nguyên bản. */
    public static SoundInstance route(SoundInstance original) {
        try {
            Identifier id = original.getId();
            if (id == null || !"minecraft".equals(id.getNamespace())) {
                return original;
            }
            String path = id.getPath();
            Env env = currentEnv();
            String event = null;
            float vol = original.getVolume();
            float pitch = 1.0f;

            if (path.startsWith("entity.player.attack.")) {
                String kind = path.substring("entity.player.attack.".length());
                String weapon = weaponNear(original.getX(), original.getY(), original.getZ());
                switch (kind) {
                    case "strong" -> event = weapon + "_hit";
                    case "weak" -> { event = weapon + "_hit"; vol *= 0.65f; pitch = 1.12f; }
                    case "nodamage" -> { event = weapon + "_hit"; vol *= 0.5f; pitch = 0.9f; }
                    case "crit" -> event = weapon + "_crit";
                    case "sweep" -> event = "sweep";
                    case "knockback" -> event = "knock";
                    default -> { return original; }
                }
            } else if (path.startsWith("item.mace.smash") || path.startsWith("item.mace.heavy_smash")) {
                event = "mace_smash";
            } else if (path.equals("item.trident.hit")) {
                event = "trident_hit";
            } else if (path.startsWith("item.spear") && path.contains("attack")) {
                event = "spear_hit";
            } else if (path.startsWith("block.") && path.endsWith(".place")) {
                String mat = path.substring("block.".length(), path.length() - ".place".length());
                event = "place_" + materialClass(mat);
                vol *= 0.9f;
                pitch = 1.0f; // bỏ pitch 0.8 mặc định của vanilla để giữ đúng nốt nhạc
            } else {
                return original;
            }

            pitch *= 0.95f + 0.10f * RAND.nextFloat();
            vol *= env.volume;
            Identifier newId = Identifier.of(PunchySoundsClient.MOD_ID, event + "_" + env.suffix);
            return new PositionedSoundInstance(SoundEvent.of(newId), original.getCategory(),
                    vol, pitch, Random.create(), original.getX(), original.getY(), original.getZ());
        } catch (Throwable t) {
            PunchySoundsClient.LOGGER.error("PunchySounds route error", t);
            return original;
        }
    }

    private static final java.util.Random RAND = new java.util.Random();

    // ---------------------------------------------------------------- môi trường
    public static Env currentEnv() {
        MinecraftClient mc = MinecraftClient.getInstance();
        ClientWorld world = mc.world;
        ClientPlayerEntity player = mc.player;
        if (world == null || player == null) return Env.DEFAULT;
        if (player.isSubmergedInWater()) return Env.UNDERWATER;
        RegistryKey<World> dim = world.getRegistryKey();
        if (dim == World.NETHER) return Env.NETHER;
        if (dim == World.END) return Env.END;
        BlockPos pos = player.getBlockPos().up();
        if (world.getLightLevel(LightType.SKY, pos) <= 2) return Env.CAVE;
        return Env.DEFAULT;
    }

    // ---------------------------------------------------------------- vũ khí
    /** Tiếng đánh của vanilla phát ngay tại vị trí kẻ tấn công -> tìm người chơi gần nhất. */
    private static String weaponNear(double x, double y, double z) {
        MinecraftClient mc = MinecraftClient.getInstance();
        ClientWorld world = mc.world;
        if (world == null) return "fist";
        AbstractClientPlayerEntity best = null;
        double bestD = 0.9 * 0.9;
        for (AbstractClientPlayerEntity p : world.getPlayers()) {
            double d = p.squaredDistanceTo(x, y, z);
            if (d < bestD) {
                bestD = d;
                best = p;
            }
        }
        if (best == null) return "fist";
        ItemStack stack = best.getMainHandStack();
        if (stack.isEmpty()) return "fist";
        String p = Registries.ITEM.getId(stack.getItem()).getPath();
        if (p.endsWith("_sword")) return "sword";
        if (p.endsWith("_axe")) return "axe";
        if (p.contains("mace")) return "mace";
        if (p.contains("trident")) return "trident";
        if (p.contains("spear")) return "spear";
        return "tool";
    }

    // ---------------------------------------------------------------- block
    private static String materialClass(String m) {
        if (has(m, "glass", "amethyst", "crystal", "ice")) return "glass";
        if (has(m, "metal", "copper", "chain", "iron", "anvil", "netherite", "lantern", "bell", "heavy_core"))
            return "metal";
        if (has(m, "wood", "bamboo", "cherry", "hanging_sign", "ladder", "scaffolding", "chiseled_bookshelf"))
            return "wood";
        if (has(m, "grass", "gravel", "sand", "wool", "snow", "moss", "root", "soul", "mud", "vine", "azalea",
                "leaves", "crop", "sprout", "fungus", "wart", "shroomlight", "slime", "honey", "sculk", "cobweb",
                "bush", "flower", "petal", "sapling", "lily", "carpet", "dirt", "clay", "powder", "candle"))
            return "soft";
        return "stone";
    }

    private static boolean has(String s, String... keys) {
        for (String k : keys) if (s.contains(k)) return true;
        return false;
    }
}
