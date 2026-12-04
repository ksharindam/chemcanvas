#!/bin/bash

check_dep()
{
  DEP=$1
  if [ -z $(which $DEP) ] ; then
    echo "Error : $DEP command not found"
    exit 1
  fi
}

check_dep appimagetool
check_dep linuxdeploy
check_dep pyuic6
check_dep pyinstaller


ARCH=`dpkg --print-architecture`
#MULTIARCH=`gcc -dumpmachine`

# enables running this script from different directory
AppDirParent="$(readlink -f "$(dirname "$0")")"
cd "$AppDirParent"

# generate ui files
pyuic6 -o ../chemcanvas/ui_mainwindow.py ../data/mainwindow.ui
# run pyinstaller
pyinstaller ../Windows/chemcanvas.spec
rm -r build


mkdir -p AppDir/usr/bin
mkdir -p AppDir/usr/lib
mkdir -p AppDir/usr/share/applications
mkdir -p AppDir/usr/share/icons/hicolor/scalable/apps
mkdir -p AppDir/usr/share/metainfo

cd AppDir

APPDIR=`pwd`

# copy executable and desktop file
cp ../../data/chemcanvas.desktop usr/share/applications/io.github.ksharindam.chemcanvas.desktop
cp ../../data/io.github.ksharindam.chemcanvas.metainfo.xml usr/share/metainfo
cp ../AppRun .

# copy pyinstaller generated files
cp -r ../dist/chemcanvas usr/lib
# remove excess library files
rm -r usr/lib/chemcanvas/_internal/lib*.so.*
rm -r usr/lib/chemcanvas/_internal/PyQt6/Qt6/plugins/*
rm -r usr/lib/chemcanvas/_internal/PyQt6/Qt6/translations
# copy some required files we deleted earlier
cp ../dist/chemcanvas/_internal/libpython* usr/lib/chemcanvas/_internal
# ------- copy Qt6 Plugins ---------
QT_PLUGIN_PATH=${APPDIR}/usr/lib/chemcanvas/_internal/PyQt6/Qt6/plugins
QT_PLUGIN_SRC=${APPDIR}/../dist/chemcanvas/_internal/PyQt6/Qt6/plugins
# this is most necessary plugin for x11 support. without it application won't launch
mkdir -p ${QT_PLUGIN_PATH}/platforms
cp ${QT_PLUGIN_SRC}/platforms/libqxcb.so ${QT_PLUGIN_PATH}/platforms

# Wayland support
cp ${QT_PLUGIN_SRC}/platforms/libqwayland-generic.so ${QT_PLUGIN_PATH}/platforms
cp -r ${QT_PLUGIN_SRC}/wayland-shell-integration ${QT_PLUGIN_PATH}
cp -r ${QT_PLUGIN_SRC}/wayland-graphics-integration-client ${QT_PLUGIN_PATH}

# save as jpeg support
mkdir -p ${QT_PLUGIN_PATH}/imageformats
cp ${QT_PLUGIN_SRC}/imageformats/libqjpeg.so ${QT_PLUGIN_PATH}/imageformats

# print support
mkdir -p ${QT_PLUGIN_PATH}/printsupport
cp ${QT_PLUGIN_SRC}/printsupport/libcupsprintersupport.so ${QT_PLUGIN_PATH}/printsupport

# using Fusion theme does not require bundling any style plugin
mkdir -p ${QT_PLUGIN_PATH}/styles
cp ${QT_PLUGIN_SRC}/styles/libqt6ct-style.so ${QT_PLUGIN_PATH}/styles
mkdir -p ${QT_PLUGIN_PATH}/platformthemes
cp ${QT_PLUGIN_SRC}/platformthemes/libqt6ct.so ${QT_PLUGIN_PATH}/platformthemes


# ----- End of Copy Qt6 Plugins ------


# cleanup
rm -r ${APPDIR}/../dist

# Deploy dependencies (--appimage-extract-and-run option is for docker)
linuxdeploy --appimage-extract-and-run --appdir .  \
    --icon-file=../../data/chemcanvas.png

# compile python bytecodes
#find usr/lib -iname '*.py' -exec python3 -m py_compile {} \;

# dump build info
#lsb_release -a > usr/share/BUILD_INFO
#ldd --version | grep GLIBC >> usr/share/BUILD_INFO
#python3 --version >> usr/share/BUILD_INFO

cd ..

# fixes firejail permission issue
chmod -R 0755 AppDir


if [ "$ARCH" = "amd64" ]; then
    appimagetool --appimage-extract-and-run -u "zsync|https://github.com/ksharindam/chemcanvas/releases/latest/download/ChemCanvas-x86_64.AppImage.zsync" AppDir
else
    appimagetool --appimage-extract-and-run AppDir
fi
