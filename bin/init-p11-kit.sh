#!/bin/sh

eval "$(p11-kit server --provider /usr/lib/x86_64-linux-gnu/pkcs11/opensc-pkcs11.so "pkcs11:model=PKCS%2315;manufacturer=Aventra%20Ltd.;serial=1122014669090235;token=MyEID%20%28UEFI%29")"
