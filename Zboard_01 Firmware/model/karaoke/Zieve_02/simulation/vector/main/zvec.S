.text
.balign 4
.global z_dot8_16
.type z_dot8_16,@function
z_dot8_16:
esp.vld.128.ip q0,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc q0,q6
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_16,.-z_dot8_16
.balign 4
.global z_dot8_32
.type z_dot8_32,@function
z_dot8_32:
esp.vld.128.ip q0,a0,16
esp.vld.128.ip q1,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_32,.-z_dot8_32
.balign 4
.global z_dot8_64
.type z_dot8_64,@function
z_dot8_64:
esp.vld.128.ip q0,a0,16
esp.vld.128.ip q1,a0,16
esp.vld.128.ip q2,a0,16
esp.vld.128.ip q3,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_64,.-z_dot8_64
.balign 4
.global z_dot8_96
.type z_dot8_96,@function
z_dot8_96:
esp.vld.128.ip q0,a0,16
esp.vld.128.ip q1,a0,16
esp.vld.128.ip q2,a0,16
esp.vld.128.ip q3,a0,16
esp.vld.128.ip q4,a0,16
esp.vld.128.ip q5,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q3,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q4,q6
esp.vmulas.s8.xacc q5,q7
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_96,.-z_dot8_96
.balign 4
.global z_dot8_128
.type z_dot8_128,@function
z_dot8_128:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc q0,q7
addi a0,a0,-128
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_128,.-z_dot8_128
.balign 4
.global z_dot8_144
.type z_dot8_144,@function
z_dot8_144:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc q0,q6
addi a0,a0,-144
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_144,.-z_dot8_144
.balign 4
.global z_dot8_192
.type z_dot8_192,@function
z_dot8_192:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc q0,q7
addi a0,a0,-192
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_192,.-z_dot8_192
.balign 4
.global z_dot8_320
.type z_dot8_320,@function
z_dot8_320:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc q0,q7
addi a0,a0,-320
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_320,.-z_dot8_320
.balign 4
.global z_dot8_768
.type z_dot8_768,@function
z_dot8_768:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s8.xacc q0,q7
addi a0,a0,-768
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot8_768,.-z_dot8_768
.balign 4
.global z_dot16_32
.type z_dot16_32,@function
z_dot16_32:
esp.vld.128.ip q0,a0,16
esp.vld.128.ip q1,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot16_32,.-z_dot16_32
.balign 4
.global z_dot16_64
.type z_dot16_64,@function
z_dot16_64:
esp.vld.128.ip q0,a0,16
esp.vld.128.ip q1,a0,16
esp.vld.128.ip q2,a0,16
esp.vld.128.ip q3,a0,16
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s16.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot16_64,.-z_dot16_64
.balign 4
.global z_dot16_128
.type z_dot16_128,@function
z_dot16_128:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc q0,q7
addi a0,a0,-128
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot16_128,.-z_dot16_128
.balign 4
.global z_dot16_192
.type z_dot16_192,@function
z_dot16_192:
1:
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q0,q7
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vld.128.ip q0,a0,16
esp.vmulas.s16.xacc q0,q7
addi a0,a0,-192
esp.movx.r.xacc.l a4
sw a4,0(a2)
addi a2,a2,4
addi a3,a3,-1
bnez a3,1b
ret
.size z_dot16_192,.-z_dot16_192
