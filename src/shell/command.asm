; m26dos standalone COMMAND.COM (clean-room, SPEC-0032 Stage 1)
; Pure INT 21h MS-DOS compatible shell executable (.COM, org 0x0100).
; Supports: VER, ECHO, DIR, TYPE, DATE, TIME, A:/B:, EXIT, and external EXEC (AX=4B00h).

bits 16
cpu 8086
org 0x0100

start:
    ; Shrink our own MCB to 8 KB (512 paragraphs) so child EXECs have plenty of RAM
    push cs
    pop ds
    push cs
    pop es
    mov bx, 0x0200              ; 512 paragraphs = 8192 bytes
    mov ah, 0x4A
    int 0x21

    mov dx, msg_cmd_banner
    mov ah, 0x09
    int 0x21

cmd_loop:
    ; Print prompt "<drv>:\<cwd>>"
    mov ah, 0x19
    int 0x21
    add al, 'A'
    mov [prompt_drv], al
    mov dx, msg_prompt
    mov ah, 0x09
    int 0x21
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc .prompt_gt
    mov si, cwd_buf
.prompt_cwd:
    lodsb
    test al, al
    jz .prompt_gt
    mov dl, al
    mov ah, 0x02
    int 0x21
    jmp .prompt_cwd
.prompt_gt:
    mov dl, '>'
    mov ah, 0x02
    int 0x21

    ; Read command line via INT 21h AH=0Ah
    mov byte [line_buf], 78
    mov dx, line_buf
    mov ah, 0x0A
    int 0x21
    call print_crlf

    ; NUL-terminate the entered text
    xor bh, bh
    mov bl, [line_buf + 1]
    mov byte [line_buf + 2 + bx], 0

    ; Skip leading spaces
    mov si, line_buf + 2
.skip_sp:
    cmp byte [si], ' '
    jne .got_cmd
    inc si
    jmp .skip_sp
.got_cmd:
    cmp byte [si], 0
    je cmd_loop

    ; Extract first token into tok_buf (uppercased)
    mov di, tok_buf
    xor cx, cx
.tok_loop:
    lodsb
    test al, al
    jz .tok_done
    cmp al, ' '
    je .tok_done
    cmp al, 'a'
    jb .tok_ok
    cmp al, 'z'
    ja .tok_ok
    sub al, 32
.tok_ok:
    cmp cx, 31
    jae .tok_loop
    stosb
    inc cx
    jmp .tok_loop
.tok_done:
    mov byte [di], 0
    ; SI points right after token; skip spaces for arg pointer
    mov [arg_ptr], si
    ; If we stopped on NUL, back up SI by 1 so arg_ptr points to NUL
    test al, al
    jnz .skip_arg_sp
    dec word [arg_ptr]
.skip_arg_sp:
    mov si, [arg_ptr]
.sa_loop:
    cmp byte [si], ' '
    jne .sa_done
    inc si
    jmp .sa_loop
.sa_done:
    mov [arg_ptr], si

    ; Drive switch: "A:", "B:", or "C:"
    cmp word [tok_buf + 1], 0x003A  ; ':' followed by NUL
    jne .chk_builtins
    mov al, [tok_buf]
    cmp al, 'A'
    jb .chk_builtins
    cmp al, 'C'
    ja .chk_builtins
    sub al, 'A'
    mov dl, al
    mov ah, 0x0E
    int 0x21
    jmp cmd_loop

.chk_builtins:
    mov si, tok_buf
    mov di, kw_ver
    call str_eq
    je do_ver

    mov di, kw_exit
    call str_eq
    je do_exit

    mov di, kw_echo
    call str_eq
    je do_echo

    mov di, kw_dir
    call str_eq
    je do_dir

    mov di, kw_cd
    call str_eq
    je do_cd

    mov di, kw_chdir
    call str_eq
    je do_cd

    ; Compact forms like "CD.." / "CD\"
    cmp word [tok_buf], 0x4443
    jne .not_cd_compact
    cmp byte [tok_buf + 2], '.'
    je .cd_compact
    cmp byte [tok_buf + 2], '\'
    je .cd_compact
    cmp byte [tok_buf + 2], '/'
    je .cd_compact
.not_cd_compact:

    mov di, kw_type
    call str_eq
    je do_type

    mov di, kw_date
    call str_eq
    je do_date

    mov di, kw_time
    call str_eq
    je do_time

    ; Otherwise try external EXEC via INT 21h AX=4B00h
    call do_exec
    jmp cmd_loop

.cd_compact:
    mov dx, tok_buf + 2
    mov ah, 0x3B
    int 0x21
    jnc cmd_loop
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
    jmp cmd_loop

do_ver:
    mov dx, msg_cmd_banner
    mov ah, 0x09
    int 0x21
    jmp cmd_loop

do_exit:
    mov ax, 0x4C00
    int 0x21

do_echo:
    mov si, [arg_ptr]
.el:
    lodsb
    test al, al
    jz .ed
    mov dl, al
    mov ah, 0x02
    int 0x21
    jmp .el
.ed:
    call print_crlf
    jmp cmd_loop

do_date:
    mov ah, 0x2A
    int 0x21                    ; CX=year, DH=mon, DL=day
    push dx
    mov ax, cx
    call print_u16
    mov dl, '-'
    mov ah, 0x02
    int 0x21
    pop dx
    push dx
    mov al, dh
    call print_u8_2d
    mov dl, '-'
    mov ah, 0x02
    int 0x21
    pop dx
    mov al, dl
    call print_u8_2d
    call print_crlf
    jmp cmd_loop

do_time:
    mov ah, 0x2C
    int 0x21                    ; CH=hr, CL=min, DH=sec
    push dx
    push cx
    mov al, ch
    call print_u8_2d
    mov dl, ':'
    mov ah, 0x02
    int 0x21
    pop cx
    mov al, cl
    call print_u8_2d
    mov dl, ':'
    mov ah, 0x02
    int 0x21
    pop dx
    mov al, dh
    call print_u8_2d
    call print_crlf
    jmp cmd_loop

do_cd:
    mov si, [arg_ptr]
    cmp byte [si], 0
    jne .cd_set
    mov ah, 0x19
    int 0x21
    add al, 'A'
    mov [prompt_drv], al
    mov dx, msg_prompt
    mov ah, 0x09
    int 0x21
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc .cd_pr_done
    mov si, cwd_buf
.cd_pr:
    lodsb
    test al, al
    jz .cd_pr_done
    mov dl, al
    mov ah, 0x02
    int 0x21
    jmp .cd_pr
.cd_pr_done:
    call print_crlf
    jmp cmd_loop
.cd_set:
    mov dx, si
    mov ah, 0x3B
    int 0x21
    jnc cmd_loop
    mov dx, msg_inv_dir
    mov ah, 0x09
    int 0x21
    jmp cmd_loop

do_dir:
    ; Set DTA to dta_buf
    mov dx, dta_buf
    mov ah, 0x1A
    int 0x21
    mov si, [arg_ptr]
    cmp byte [si], 0
    je .dir_all
    mov dx, si
    jmp .dir_find
.dir_all:
    mov dx, pat_all
.dir_find:
    mov cx, 0x10
    mov ah, 0x4E
    int 0x21
    jc .dir_done
.dir_loop:
    mov si, dta_buf + 30        ; ASCIIZ filename in DTA
.dn:
    lodsb
    test al, al
    jz .dn_done
    mov dl, al
    mov ah, 0x02
    int 0x21
    jmp .dn
.dn_done:
    test byte [dta_buf + 21], 0x10
    jz .dn_nl
    mov dx, msg_dir_tag
    mov ah, 0x09
    int 0x21
.dn_nl:
    call print_crlf
    mov ah, 0x4F
    int 0x21
    jnc .dir_loop
.dir_done:
    jmp cmd_loop

do_type:
    mov dx, [arg_ptr]
    mov si, dx
    cmp byte [si], 0
    je .type_err
    mov ax, 0x3D00              ; OPEN read-only
    int 0x21
    jc .type_err
    mov [file_handle], ax
.type_loop:
    mov bx, [file_handle]
    mov cx, 128
    mov dx, io_buf
    mov ah, 0x3F
    int 0x21
    jc .type_close
    test ax, ax
    jz .type_close
    mov cx, ax
    mov si, io_buf
.type_out:
    lodsb
    mov dl, al
    mov ah, 0x02
    int 0x21
    loop .type_out
    jmp .type_loop
.type_close:
    mov bx, [file_handle]
    mov ah, 0x3E
    int 0x21
    jmp cmd_loop
.type_err:
    mov dx, msg_not_found
    mov ah, 0x09
    int 0x21
    jmp cmd_loop

do_exec:
    ; Build child command tail in child_tail (length, text, CR)
    mov si, [arg_ptr]
    mov di, child_tail + 1
    xor cx, cx
    cmp byte [si], 0
    je .tail_done
    mov byte [di], ' '
    inc di
    inc cx
.tl:
    lodsb
    test al, al
    jz .tail_done
    stosb
    inc cx
    cmp cx, 60
    jb .tl
.tail_done:
    mov byte [di], 0x0D
    mov [child_tail], cl

    ; EXEC parameter block
    mov word [epb_env], 0
    mov word [epb_cmd_off], child_tail
    mov word [epb_cmd_seg], cs
    mov word [epb_fcb1_off], 0x5C
    mov word [epb_fcb1_seg], cs
    mov word [epb_fcb2_off], 0x6C
    mov word [epb_fcb2_seg], cs

    mov dx, tok_buf
    mov bx, epb
    mov ax, 0x4B00
    int 0x21
    jnc .exec_ok

    ; If filename part has no extension, retry with .COM then .EXE
    mov si, tok_buf
    xor ah, ah                  ; AH=1 if '.' seen in basename
.chk_ext:
    lodsb
    test al, al
    jz .chk_ext_done
    cmp al, '\'
    je .chk_ext_reset
    cmp al, '/'
    je .chk_ext_reset
    cmp al, ':'
    je .chk_ext_reset
    cmp al, '.'
    jne .chk_ext
    mov ah, 1
    jmp .chk_ext
.chk_ext_reset:
    xor ah, ah
    jmp .chk_ext
.chk_ext_done:
    test ah, ah
    jnz .exec_bad

    ; Copy tok_buf -> exec_buf, append ".COM"
    mov si, tok_buf
    mov di, exec_buf
.cp_exec:
    lodsb
    test al, al
    jz .cp_exec_done
    stosb
    jmp .cp_exec
.cp_exec_done:
    push di                     ; save extension position
    mov si, ext_com
    mov cx, 5
    rep movsb
    mov dx, exec_buf
    mov bx, epb
    mov ax, 0x4B00
    int 0x21
    pop di
    jnc .exec_ok

    ; Try ".EXE"
    mov si, ext_exe
    mov cx, 5
    rep movsb
    mov dx, exec_buf
    mov bx, epb
    mov ax, 0x4B00
    int 0x21
    jnc .exec_ok

.exec_bad:
    mov dx, msg_bad_cmd
    mov ah, 0x09
    int 0x21
.exec_ok:
    ret

; str_eq: DS:SI == DS:DI (NUL-terminated) -> ZF=1 if equal
str_eq:
    push si
    push di
.sl:
    mov al, [si]
    mov ah, [di]
    cmp al, ah
    jne .ne
    test al, al
    jz .eq
    inc si
    inc di
    jmp .sl
.eq:
    xor ax, ax
    pop di
    pop si
    ret
.ne:
    pop di
    pop si
    ret

print_crlf:
    mov dx, msg_crlf
    mov ah, 0x09
    int 0x21
    ret

print_u8_2d:
    xor ah, ah
    mov bl, 10
    div bl                      ; AL=tens, AH=ones
    push ax
    add al, '0'
    mov dl, al
    mov ah, 0x02
    int 0x21
    pop ax
    add ah, '0'
    mov dl, ah
    mov ah, 0x02
    int 0x21
    ret

print_u16:
    mov bx, 10
    xor cx, cx
.div:
    xor dx, dx
    div bx
    push dx
    inc cx
    test ax, ax
    jnz .div
.pr:
    pop dx
    add dl, '0'
    mov ah, 0x02
    int 0x21
    loop .pr
    ret

%ifdef USE_VERSION_INC
%include "build/version.inc"
%endif
%ifndef M26DOS_VER
%define M26DOS_VER "0.1.3"
%endif
msg_cmd_banner: db "m26dos COMMAND.COM ", M26DOS_VER, 0x0D, 0x0A, "$"
msg_prompt:
prompt_drv:     db "A:\$"
msg_crlf:       db 0x0D, 0x0A, "$"
msg_bad_cmd:    db "Bad command or file name", 0x0D, 0x0A, "$"
msg_not_found:  db "File not found", 0x0D, 0x0A, "$"
msg_inv_dir:    db "Invalid directory", 0x0D, 0x0A, "$"
msg_dir_tag:    db " <DIR>$"
pat_all:        db "*.*", 0

kw_ver:         db "VER", 0
kw_exit:        db "EXIT", 0
kw_echo:        db "ECHO", 0
kw_dir:         db "DIR", 0
kw_cd:          db "CD", 0
kw_chdir:       db "CHDIR", 0
kw_type:        db "TYPE", 0
kw_date:        db "DATE", 0
kw_time:        db "TIME", 0
ext_com:        db ".COM", 0
ext_exe:        db ".EXE", 0

arg_ptr:        dw 0
file_handle:    dw 0
cwd_buf:        times 64 db 0
line_buf:       times 82 db 0
tok_buf:        times 34 db 0
exec_buf:       times 40 db 0
child_tail:     times 64 db 0
dta_buf:        times 48 db 0
io_buf:         times 128 db 0

epb:
epb_env:        dw 0
epb_cmd_off:    dw 0
epb_cmd_seg:    dw 0
epb_fcb1_off:   dw 0
epb_fcb1_seg:   dw 0
epb_fcb2_off:   dw 0
epb_fcb2_seg:   dw 0
