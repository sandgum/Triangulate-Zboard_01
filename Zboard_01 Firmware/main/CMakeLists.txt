idf_component_register(SRCS "main.c" "audio.c" "classic.c" "ble.c" "ota.c" "dsp.c" "buttons.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES bt nvs_flash esp_driver_i2c esp_driver_gpio esp_driver_i2s
                  esp_psram esp_timer esp_app_format app_update mbedtls)
