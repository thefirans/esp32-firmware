#pragma once

#include <stdlib.h>
#include "esp_err.h"

namespace sb_config {
    extern const char* KEY;
    extern const char* WIFI_RECONNECT_DELAY_MIN;
}

esp_err_t sb_config_init(void);
esp_err_t sb_config_get(const char *key, char *value, size_t* size);
esp_err_t sb_config_set(const char *key, const void *value);
esp_err_t sb_config_commit(void);

uint32_t sb_config_get_wifi_reconnect_delay_min(void);
esp_err_t sb_config_set_wifi_reconnect_delay_min(uint32_t minutes);