# The dongle firmware's own CAN driver and ELM327 interpreter, not copies. fw.sh makes them visible here.
set(dongle ../../obd2_dongle/main)
idf_component_register(SRCS main.c ${dongle}/can.c ${dongle}/elm.c ${dongle}/policy.c
                       INCLUDE_DIRS ${dongle}
                       PRIV_REQUIRES esp_timer esp_driver_gpio esp_driver_twai esp_driver_usb_serial_jtag)
target_link_options(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=esp_panic_handler")
