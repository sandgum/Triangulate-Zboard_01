idf_component_register(SRCS "bench.c" "dsp.c" "separator.c" "zvec.S"
    PRIV_REQUIRES esp_psram esp_timer
    INCLUDE_DIRS "." EMBED_FILES "music.bin" "w8v.bin")
target_compile_definitions(${COMPONENT_LIB} PUBLIC STEM_DELAYED STEM_REFINED STEM_KARAOKE)
set_source_files_properties(separator.c dsp.c PROPERTIES COMPILE_OPTIONS "-O3")
