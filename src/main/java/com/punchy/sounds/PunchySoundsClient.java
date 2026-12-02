package com.punchy.sounds;

import net.fabricmc.api.ClientModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class PunchySoundsClient implements ClientModInitializer {
    public static final String MOD_ID = "punchysounds";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitializeClient() {
        LOGGER.info("PunchySounds loaded: PVP / block place / environment sounds");
    }
}
