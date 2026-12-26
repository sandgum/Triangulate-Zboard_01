.text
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
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,4(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,8(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,12(a2)
addi a2,a2,16
addi a3,a3,-4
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
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,4(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,8(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,12(a2)
addi a2,a2,16
addi a3,a3,-4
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
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q3,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q4,q6
esp.vmulas.s8.xacc q5,q7
esp.movx.r.xacc.l a4
sw a4,4(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q3,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q4,q6
esp.vmulas.s8.xacc q5,q7
esp.movx.r.xacc.l a4
sw a4,8(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s8.xacc.ld.ip q6,a1,16,q3,q7
esp.vmulas.s8.xacc.ld.ip q7,a1,16,q4,q6
esp.vmulas.s8.xacc q5,q7
esp.movx.r.xacc.l a4
sw a4,12(a2)
addi a2,a2,16
addi a3,a3,-4
bnez a3,1b
ret
.size z_dot8_96,.-z_dot8_96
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
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,4(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,8(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc q1,q7
esp.movx.r.xacc.l a4
sw a4,12(a2)
addi a2,a2,16
addi a3,a3,-4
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
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s16.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,4(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s16.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,8(a2)
esp.zero.xacc
esp.vld.128.ip q6,a1,16
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q0,q6
esp.vmulas.s16.xacc.ld.ip q6,a1,16,q1,q7
esp.vmulas.s16.xacc.ld.ip q7,a1,16,q2,q6
esp.vmulas.s16.xacc q3,q7
esp.movx.r.xacc.l a4
sw a4,12(a2)
addi a2,a2,16
addi a3,a3,-4
bnez a3,1b
ret
.size z_dot16_64,.-z_dot16_64
