# Punchy Sounds (Fabric 1.21.11, client-only)

- PVP: mỗi vũ khí một bộ âm riêng (tay không, kiếm, rìu, chùy, đinh ba, giáo, công cụ khác) + âm đòn chí mạng, quét kiếm, hất lùi, chùy đập.
- Đặt block: 5 nhóm (đá, gỗ, mềm/đất-cỏ-cát, kính/pha lê, kim loại), mỗi nhóm 3 biến thể theo nốt ngũ cung.
- Môi trường: bình thường / hang (vang) / dưới nước (đục) / Nether (dội kim loại) / End (lung linh).
- Chỉ cần cài ở client, dùng được trên server vanilla.

## Build
1. Cần JDK 21. Lấy `gradlew`, `gradlew.bat`, `gradle/wrapper/gradle-wrapper.jar` từ Fabric example mod (hoặc chạy `gradle wrapper --gradle-version 9.2.1`).
2. `./gradlew build` -> jar nằm ở `build/libs/punchy-sounds-1.0.0.jar`.
3. Bỏ jar vào `mods/` cùng Fabric API 0.141.1+1.21.11.

## Tinh chỉnh âm
Sửa `tools/generate_sounds.py` (bảng ATTACK, hàm place_*, env_*), chạy `python3 tools/generate_sounds.py` (cần numpy, scipy, ffmpeg).
Hệ số âm lượng theo môi trường: `SoundRouter.Env`. Nếu build lỗi tên hàm/lớp, kiểm tra `SoundManagerMixin` và `SoundRouter` (Yarn 1.21.11+build.4).
