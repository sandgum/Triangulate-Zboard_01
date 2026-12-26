#pragma once
#include <stdint.h>
// Dot products of one input with each of the rows. Rows come in fours, everything 16-byte aligned.
extern void z_dot8_32(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_64(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_96(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot16_32(const int16_t *,const int16_t *,int32_t *,int);
extern void z_dot16_64(const int16_t *,const int16_t *,int32_t *,int);
