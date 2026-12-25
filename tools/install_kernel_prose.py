"""The man page texts of the diagnostics for a kernel of your own (I06xx), read by gen-install-docs.py.
SPDX-License-Identifier: Apache-2.0"""

HANDBOOK = "Read the handbook page `kernel-by-hand.md`, section "

PROSE = {
    "I0601": dict(
        MEANING="`/usr/lib/modules` of the new system has more than one directory, one for each kernel version.",
        RATIONALE="A bootc image holds exactly one kernel. With two, nothing says which one starts.",
        RESOLUTION=HANDBOOK + "7 (Into your system).",
        VERIFICATION="`bootc container lint` passes and `pzck` prints no I0601."),
    "I0602": dict(
        MEANING="`modules.dep` of a kernel is not there, is empty, or lists files that are not there.",
        RATIONALE="The initramfs is made from the modules. Without them the disk, the keyboard or the file system "
                  "has no driver at start.",
        RESOLUTION=HANDBOOK + "7 (Into your system).",
        VERIFICATION="`pzck` prints no I0602."),
    "I0603": dict(
        MEANING="The `config` file beside a kernel of your own does not set an option that this system needs to "
                "start, or the file is not there. A kernel with a Fedora version number is not judged.",
        RATIONALE="Without these options the kernel stops before the login screen.",
        RESOLUTION=HANDBOOK + "4 (The configuration), and the table in `ref-kernel-by-hand.md`.",
        VERIFICATION="`pzck` prints no I0603."),
    "I0604": dict(
        MEANING="Secure Boot is on and the kernel file carries no signature at all.",
        RATIONALE="The boot loader refuses to start such a kernel.",
        RESOLUTION=HANDBOOK + "6 (Build and sign).",
        VERIFICATION="`sbverify --list` on the file shows a signature and `pzck` prints no I0604."),
    "I0605": dict(
        MEANING="Secure Boot is on, the kernel of your own is signed, and no certificate in that signature is "
                "enrolled or waiting to be enrolled.",
        RATIONALE="The boot loader refuses a kernel signed by a key that the computer does not know.",
        RESOLUTION=HANDBOOK + "8 (Enroll your key).",
        VERIFICATION="`mokutil --test-key` on your certificate and `pzck` prints no I0605."),
    "I0606": dict(
        MEANING="Secure Boot is on and module files of a kernel of your own end without a signature. Only a sample "
                "of the files is read.",
        RATIONALE="A locked down kernel loads no unsigned module.",
        RESOLUTION=HANDBOOK + "6 (Build and sign).",
        VERIFICATION="`modinfo -F signer` names a signer and `pzck` prints no I0606."),
    "I0607": dict(
        MEANING="A file of the new system holds a private key: either a file in the folder of the Containerfile, or "
                "the key that signed the kernel.",
        RATIONALE="Whoever can read the image can sign a kernel that your computer then starts. A key that was in "
                  "an image stays in its layers and on every copy of it.",
        RESOLUTION=HANDBOOK + "5 (Your signing key). A key that was in an image is no longer secret.",
        VERIFICATION="`pzck` prints no I0607."),
}
