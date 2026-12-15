#pragma once
#include <stdint.h>
extern void z_dot8_16(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_32(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_64(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_96(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_128(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_144(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_192(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_320(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot8_768(const int8_t *,const int8_t *,int32_t *,int);
extern void z_dot16_32(const int16_t *,const int16_t *,int32_t *,int);
extern void z_dot16_64(const int16_t *,const int16_t *,int32_t *,int);
extern void z_dot16_128(const int16_t *,const int16_t *,int32_t *,int);
extern void z_dot16_192(const int16_t *,const int16_t *,int32_t *,int);
static inline void rows8(const int8_t *x,const int8_t *w,int32_t *r,int rows,int n){
switch(n){
case 16: z_dot8_16(x,w,r,rows);break;
case 32: z_dot8_32(x,w,r,rows);break;
case 64: z_dot8_64(x,w,r,rows);break;
case 96: z_dot8_96(x,w,r,rows);break;
case 128: z_dot8_128(x,w,r,rows);break;
case 144: z_dot8_144(x,w,r,rows);break;
case 192: z_dot8_192(x,w,r,rows);break;
case 320: z_dot8_320(x,w,r,rows);break;
case 768: z_dot8_768(x,w,r,rows);break;
default: __builtin_trap();
}}
extern void z_dot16_96(const int16_t *,const int16_t *,int32_t *,int);
