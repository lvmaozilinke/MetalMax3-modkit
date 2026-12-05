
enter:
 push {r4,r5,r6,lr}
 mov r4,r0
 ldr r1,expected_arg
 cmp r4,r1
 bne enter_done
 ldr r6,core_state
 ldr r0,[r6]
 cmp r0,#0
 bne enter_done
 ldr r5,root0
 ldr r0,[r5]
 cmp r0,#0
 bne enter_done
 ldr r0,nav_addr
 str r0,[r5]
 mov r0,r4
 ldr r3,original
 blx r3
 ldr r0,[r6]
 movs r1,#0
 str r1,[r6]
 str r1,[r5]
 cmp r0,#0
 beq enter_done
 ldr r3,release
 blx r3
enter_done:
 movs r0,#0
 pop {r4,r5,r6,pc}

pick_child:
 push {r4,r5,r6,lr}
 bl acquire_core
 cmp r0,#0
 beq pick_failed
 ldr r0,[r4]
 str r0,[r4,#0x24]
 pop {r4,r5,r6,pc}
pick_failed:
 pop {r4,r5,r6}
 pop {r0}
 ldr r3,retry_pc
 bx r3

acquire_core:
 push {r4,r5,r6,r7,lr}
 sub sp,#4
 ldr r4,core_state
 ldr r0,[r4]
 cmp r0,#0
 bne core_done
 ldr r0,total_bytes
 ldr r3,allocator
 blx r3
 cmp r0,#0
 beq core_done
 mov r5,r0
 ldr r0,core_id
 mov r1,r5
 ldr r2,meta_file_bytes
 bl read_exact
 cmp r0,#0
 beq core_bad
 ldr r0,meta_prefix_bytes
 adds r6,r5,r0
 ldr r7,meta_reloc_count
 movs r3,#3
core_reloc_loop:
 ldmia r6!,{r1}
 cmp r1,r0
 bhs core_bad
 tst r1,r3
 bne core_bad
 ldr r2,[r5,r1]
 cmp r2,r0
 bhs core_bad
 adds r2,r2,r5
 str r2,[r5,r1]
 subs r7,#1
 bne core_reloc_loop
 ldr r0,meta_file_bytes
 adds r0,r5,r0
 movs r1,#0
 str r1,[r0,#0]
 str r1,[r0,#4]
 str r1,[r0,#8]
 str r5,[r4]
 ldr r0,root0
 str r5,[r0]
 mov r0,r5
 b core_done
core_bad:
 mov r0,r5
 ldr r3,release
 blx r3
 movs r0,#0
core_done:
 add sp,#4
 pop {r4,r5,r6,r7,pc}

resolve_text:
 cmp r0,#0
 bmi text_encoded
 bx lr
text_encoded:
 push {r4,r5,r6,r7,lr}
 sub sp,#4
 mov r4,r0
 mov r5,r1
 ldr r6,nav_index
 movs r7,#9
nav_loop:
 ldmia r6!,{r0,r1}
 cmp r0,r4
 beq nav_copy
 subs r7,#1
 bne nav_loop
 b child_text
nav_copy:
 lsls r0,r4,#21
 lsrs r0,r0,#21
 adds r6,r5,r0
 mov r2,r6
nav_copy_next:
 ldrh r3,[r1,#0]
 strh r3,[r2,#0]
 adds r1,#2
 adds r2,#2
 cmp r3,#0
 bne nav_copy_next
 mov r0,r6
 b text_done
child_text:
 ldr r6,core_state
 ldr r6,[r6]
 cmp r6,#0
 beq text_blank
 lsls r0,r4,#1
 lsrs r0,r0,#12
 cmp r0,#87
 bhs text_blank
 adds r0,#1
 ldr r1,meta_file_bytes
 adds r6,r6,r1
 ldr r2,[r6,#0]
 cmp r2,r0
 beq hit_0
 ldr r2,[r6,#4]
 cmp r2,r0
 beq hit_1
 ldr r7,[r6,#8]
 movs r3,#1
 eors r7,r3
 lsls r3,r7,#2
 movs r1,#0
 str r1,[r6,r3]
 str r0,[sp]
 ldr r3,first_id_minus_one
 adds r0,r0,r3
 lsls r1,r7,#11
 adds r1,#12
 adds r1,r6,r1
 ldr r2,page_bytes
 bl read_exact
 cmp r0,#0
 beq text_blank
 ldr r0,[sp]
 lsls r1,r7,#2
 str r0,[r6,r1]
 b slot_ready
hit_0:
 movs r7,#0
 b slot_ready
hit_1:
 movs r7,#1
slot_ready:
 str r7,[r6,#8]
 lsls r0,r7,#11
 adds r0,#12
 adds r0,r6,r0
 mov r1,r5
 lsls r3,r4,#21
 lsrs r3,r3,#21
 adds r3,r3,r5
 str r3,[sp]
 movs r3,#3
 tst r1,r3
 bne unaligned_copy
 movs r7,#128
aligned_loop:
 ldmia r0!,{r2,r3,r4,r5}
 stmia r1!,{r2,r3,r4,r5}
 subs r7,#1
 bne aligned_loop
 b page_done
unaligned_copy:
 ldr r7,page_bytes
byte_loop:
 ldrb r2,[r0,#0]
 strb r2,[r1,#0]
 adds r0,#1
 adds r1,#1
 subs r7,#1
 bne byte_loop
page_done:
 ldr r0,[sp]
 b text_done
text_blank:
 movs r0,#0
 strb r0,[r5,#0]
 strb r0,[r5,#1]
 mov r0,r5
text_done:
 add sp,#4
 pop {r4,r5,r6,r7,pc}

read_exact:
 push {r4,r5,r6,r7,lr}
 sub sp,#92
 mov r4,r1
 mov r5,r2
 str r0,[sp,#80]
 mov r0,sp
 add r1,sp,#80
 ldr r3,fs_open
 blx r3
 cmp r0,#0
 beq io_done
 mov r0,sp
 mov r1,r4
 mov r2,r5
 ldr r3,fs_read
 blx r3
 mov r6,r0
 mov r0,sp
 ldr r3,fs_close
 blx r3
 movs r0,#0
 cmp r6,r5
 bne io_done
 movs r0,#1
io_done:
 add sp,#92
 pop {r4,r5,r6,r7,pc}

.align 2
expected_arg: .word 0x0228BF60
root0: .word 0x0228BF68
original: .word 0x02284A81
release: .word 0x02026CE9
retry_pc: .word 0x02284AD7
allocator: .word @ALLOC@
fs_open: .word 0x0202D739
fs_read: .word 0x02006E7D
fs_close: .word 0x02006DD9
core_id: .word @CORE_ID@
first_id_minus_one: .word @PAGE_START_MINUS_ONE@
meta_prefix_bytes: .word @PREFIX@
meta_file_bytes: .word @META_SIZE@
meta_reloc_count: .word @REFS@
total_bytes: .word @ALLOCATION@
page_bytes: .word 2048
core_state: .word state_word
nav_addr: .word nav_rows
nav_index: .word nav_pairs
state_word: .word 0
.word 0x4C415A59
.word enter+1, pick_child+1, resolve_text+1, read_exact+1, state_word, nav_rows, acquire_core+1
nav_rows:
@NAV_ROWS@
.align 2
nav_pairs:
@NAV_PAIRS@
@NAV_TEXT@