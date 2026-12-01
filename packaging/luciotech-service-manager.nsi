; Instalador de Windows para LucioTech Service Manager (§24).
;
; Este archivo es una plantilla: `packaging/build-windows.ps1` copia el .nsi a build/dist,
; sustituye VERSION, INSTALLER_NAME y DisplayVersion, y lo compila con makensis.
;
; El ejecutable y sus dependencias ya vienen compilados por Nuitka en la carpeta
; LucioTechServiceManager; aquí solo se empaqueta todo en un instalador por usuario, sin
; permisos de administrador.

!define APP_NAME "LucioTech Service Manager"
!define APP_DIR "LucioTechServiceManager"
!define VERSION "0.1.0.0"
!define COPYRIGHT "Washington Indacochea Delgado 2026"
!define DESCRIPTION "Recepcion, diagnostico y reparacion de equipos"
!define LICENSE_TXT "LICENSE"
!define INSTALLER_NAME "LucioTechServiceManager-0.1.0-setup.exe"
!define MAIN_APP_EXE "LucioTechServiceManager\luciotech-service-manager.exe"
!define WEB_SITE "https://github.com/wachin/LucioTech-Service-Manager"

VIProductVersion "${VERSION}"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "CompanyName" "Ing. Lucio"
VIAddVersionKey "LegalCopyright" "${COPYRIGHT}"
VIAddVersionKey "FileDescription" "${DESCRIPTION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "InternalName" "${APP_NAME} Installer"
VIAddVersionKey "OriginalFilename" "${INSTALLER_NAME}"

SetCompressor ZLIB
Name "${APP_NAME}"
Caption "${APP_NAME}"
OutFile "${INSTALLER_NAME}"
BrandingText "${APP_NAME}"
XPStyle on
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\${APP_DIR}"
Icon "luciotech-service-manager.ico"
UninstallIcon "luciotech-service-manager.ico"

!include "MUI.nsh"

!define MUI_ABORTWARNING
!define MUI_ICON "luciotech-service-manager.ico"
!define MUI_UNICON "luciotech-service-manager.ico"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "nsis-header.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP "nsis-welcome.bmp"
!define MUI_WELCOMEPAGE_TITLE "$(WelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${LICENSE_TXT}"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${MAIN_APP_EXE}"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "Spanish"
!insertmacro MUI_LANGUAGE "English"

LangString WelcomeTitle ${LANG_SPANISH} "Bienvenido a ${APP_NAME}"
LangString WelcomeTitle ${LANG_ENGLISH} "Welcome to ${APP_NAME}"
LangString WelcomeText ${LANG_SPANISH} "Este asistente instalara ${APP_NAME}, el programa del taller para registrar la recepcion, el diagnostico, la reparacion y la entrega de los equipos.$\r$\n$\r$\nLos datos se guardan en tu carpeta de usuario, no se envia nada a internet.$\r$\n$\r$\nPresiona Siguiente para continuar."
LangString WelcomeText ${LANG_ENGLISH} "This wizard will install ${APP_NAME}, the workshop program for recording the reception, diagnosis, repair and delivery of equipment.$\r$\n$\r$\nYour data is stored in your user folder and nothing is sent to the internet.$\r$\n$\r$\nClick Next to continue."
LangString SectionMain ${LANG_SPANISH} "Programa principal"
LangString SectionMain ${LANG_ENGLISH} "Main program"
LangString SectionStartMenu ${LANG_SPANISH} "Accesos en el menu Inicio"
LangString SectionStartMenu ${LANG_ENGLISH} "Start Menu shortcuts"
LangString SectionDesktop ${LANG_SPANISH} "Acceso directo en el Escritorio"
LangString SectionDesktop ${LANG_ENGLISH} "Desktop shortcut"
LangString SectionWebsite ${LANG_SPANISH} "Enlace al sitio del proyecto"
LangString SectionWebsite ${LANG_ENGLISH} "Project website link"

Function .onInit
  System::Call "kernel32::GetUserDefaultUILanguage() i .r0"
  IntOp $1 $0 & 0x3ff
  IntCmp $1 9 0 +2 +2
    StrCpy $LANGUAGE ${LANG_ENGLISH}
  IntCmp $1 10 0 +2 +2
    StrCpy $LANGUAGE ${LANG_SPANISH}
FunctionEnd

Function un.onInit
  System::Call "kernel32::GetUserDefaultUILanguage() i .r0"
  IntOp $1 $0 & 0x3ff
  IntCmp $1 9 0 +2 +2
    StrCpy $LANGUAGE ${LANG_ENGLISH}
  IntCmp $1 10 0 +2 +2
    StrCpy $LANGUAGE ${LANG_SPANISH}
FunctionEnd

Section "$(SectionMain)" SecMain
SectionIn RO
SetOverwrite ifnewer
SetOutPath "$INSTDIR"
File /r "LucioTechServiceManager"
File "LICENSE"
WriteUninstaller "$INSTDIR\uninstall.exe"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayName" "${APP_NAME}"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "UninstallString" "$INSTDIR\uninstall.exe"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayIcon" "$INSTDIR\${MAIN_APP_EXE}"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayVersion" "0.1.0"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "Publisher" "Ing. Lucio"
WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "URLInfoAbout" "${WEB_SITE}"
WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "NoModify" 1
WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "NoRepair" 1
SectionEnd

Section "$(SectionStartMenu)" SecStartMenu
SetOutPath "$INSTDIR"
CreateDirectory "$SMPROGRAMS\${APP_NAME}"
CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${MAIN_APP_EXE}" "" "$INSTDIR\${MAIN_APP_EXE}"
CreateShortCut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\uninstall.exe" "" "$INSTDIR\uninstall.exe"
SectionEnd

Section "$(SectionDesktop)" SecDesktop
SetOutPath "$INSTDIR"
CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${MAIN_APP_EXE}" "" "$INSTDIR\${MAIN_APP_EXE}"
SectionEnd

Section "$(SectionWebsite)" SecWebsite
SetOutPath "$INSTDIR"
CreateDirectory "$SMPROGRAMS\${APP_NAME}"
WriteIniStr "$INSTDIR\${APP_NAME} website.url" "InternetShortcut" "URL" "${WEB_SITE}"
CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME} Website.lnk" "$INSTDIR\${APP_NAME} website.url"
SectionEnd

; El desinstalador borra solo lo que instalo. La base de datos, las fotos y los respaldos
; viven en %APPDATA%\luciotech-service-manager y se conservan a proposito: son del taller.
Section Uninstall
RmDir /r "$INSTDIR"
Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
Delete "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk"
Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME} Website.lnk"
Delete "$DESKTOP\${APP_NAME}.lnk"
RmDir "$SMPROGRAMS\${APP_NAME}"
DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"
SectionEnd
