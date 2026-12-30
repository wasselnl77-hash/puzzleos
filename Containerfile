# flsh and spare-root for the spare piece (flshbos); the compiler stays in this stage
FROM quay.io/fedora/fedora:45 AS flshbos
COPY build_files/flshbos /src
RUN dnf5 install -y gcc make && mkdir /out && cd /src/flsh && \
    CFLAGS="-O2 -fstack-protector-strong -D_FORTIFY_SOURCE=3" LDFLAGS="-Wl,-z,relro,-z,now" make -s && \
    gcc -O2 -Wall -Wextra -Werror -fstack-protector-strong -Wl,-z,relro,-z,now -o /out/spare-root /src/spare-root.c && \
    strip -o /out/flsh flsh && strip /out/spare-root

# DAV (the music bars) and Quick Settings of the small desktops, both in Coal; the compiler stays in this stage
FROM quay.io/fedora/fedora:45 AS coal
COPY build_files/coal /src
RUN sh /src/get-coal.sh /coal && cd /src && mkdir /out && \
    for f in child dav quick; do /coal/bin/coal test $f.coal || exit 1; done && \
    /coal/bin/coal build dav.coal -o /out/puzzle-dav --own --any && \
    /coal/bin/coal build quick.coal -o /out/puzzle-quick --own --any

# Allow build scripts to be referenced without being copied into the final image
FROM scratch AS ctx
COPY build_files /
COPY system_files /system_files
COPY --from=flshbos /out /flshbos-bin
COPY --from=coal /out /coal-bin

# Base Image
FROM ghcr.io/ublue-os/kinoite-main:latest
## Other possible base images include:
# FROM ghcr.io/ublue-os/bazzite:testing
# FROM ghcr.io/ublue-os/aurora:stable
# FROM ghcr.io/ublue-os/bluefin-nvidia-open:stable
# 
# ... and so on, here are more base images
# Universal Blue Images: https://github.com/orgs/ublue-os/packages
# Fedora base image: quay.io/fedora/fedora-bootc:44
# CentOS base images: quay.io/centos-bootc/centos-bootc:stream10

### [IM]MUTABLE /opt
## Some bootable images, like Fedora, have /opt symlinked to /var/opt, in order to
## make it mutable/writable for users. However, some packages write files to this directory,
## thus its contents might be wiped out when bootc deploys an image, making it troublesome for
## some packages. Eg, google-chrome, docker-desktop.
##
## Uncomment the following line if one desires to make /opt immutable and be able to be used
## by the package manager.

# RUN rm /opt && mkdir /opt

### MODIFICATIONS
## make modifications desired in your image and install packages by modifying the build.sh script
## the following RUN directive does all the things required to run "build.sh" as recommended.

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build.sh

### LINTING
## Verify final image and contents are correct.
RUN bootc container lint
