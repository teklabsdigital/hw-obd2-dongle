set(srcs main.c can.c ble.c elm.c policy.c)
if(CONFIG_OBD_BENCH)
    list(APPEND srcs bench.c sim.c)
endif()
idf_component_register(SRCS ${srcs}
                       PRIV_REQUIRES esp_app_format bt nvs_flash esp_adc esp_timer esp_driver_gpio esp_driver_twai
                                     esp_driver_usb_serial_jtag)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -Wno-unused-parameter
                       -Wno-missing-field-initializers -Wno-sign-compare)
target_link_options(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=esp_panic_handler")
