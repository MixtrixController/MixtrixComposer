#include "FileAssociation.hpp"
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>

#ifdef _WIN32
#include <windows.h>
#include <shlobj.h>
#endif

namespace Trisuka::Core {

bool FileAssociation::registerTcpAssociation(const QString& customExePath) {
#ifdef _WIN32
    QString exePath = customExePath;
    if (exePath.isEmpty()) {
        exePath = QCoreApplication::applicationFilePath();
    }
    exePath = QDir::toNativeSeparators(exePath);

    // 1. HKCU\Software\Classes\.tcp = TrisukaComposer.Project
    HKEY hKeyDotTcp;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Classes\\.tcp", 0, nullptr,
                        REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKeyDotTcp, nullptr) == ERROR_SUCCESS) {
        const wchar_t progId[] = L"TrisukaComposer.Project";
        RegSetValueExW(hKeyDotTcp, nullptr, 0, REG_SZ, (const BYTE*)progId, (wcslen(progId) + 1) * sizeof(wchar_t));
        RegCloseKey(hKeyDotTcp);
    } else {
        return false;
    }

    // 2. HKCU\Software\Classes\TrisukaComposer.Project = Trisuka Composer Project File
    HKEY hKeyProg;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Classes\\TrisukaComposer.Project", 0, nullptr,
                        REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKeyProg, nullptr) == ERROR_SUCCESS) {
        const wchar_t desc[] = L"Trisuka Composer Project File";
        RegSetValueExW(hKeyProg, nullptr, 0, REG_SZ, (const BYTE*)desc, (wcslen(desc) + 1) * sizeof(wchar_t));
        RegCloseKey(hKeyProg);
    }

    // 3. HKCU\Software\Classes\TrisukaComposer.Project\shell\open\command = "exe" "%1"
    HKEY hKeyCmd;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Classes\\TrisukaComposer.Project\\shell\\open\\command", 0, nullptr,
                        REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKeyCmd, nullptr) == ERROR_SUCCESS) {
        std::wstring cmdStr = L"\"" + exePath.toStdWString() + L"\" \"%1\"";
        RegSetValueExW(hKeyCmd, nullptr, 0, REG_SZ, (const BYTE*)cmdStr.c_str(), (cmdStr.length() + 1) * sizeof(wchar_t));
        RegCloseKey(hKeyCmd);
    }

    // 4. Default Icon
    QString appIcon = QDir(QCoreApplication::applicationDirPath()).filePath("assets/icons/app_icon.png");
    if (!QFileInfo::exists(appIcon)) {
        appIcon = exePath; // Fallback to exe icon
    }
    appIcon = QDir::toNativeSeparators(appIcon);

    HKEY hKeyIcon;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Classes\\TrisukaComposer.Project\\DefaultIcon", 0, nullptr,
                        REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKeyIcon, nullptr) == ERROR_SUCCESS) {
        std::wstring iconStr = appIcon.toStdWString();
        RegSetValueExW(hKeyIcon, nullptr, 0, REG_SZ, (const BYTE*)iconStr.c_str(), (iconStr.length() + 1) * sizeof(wchar_t));
        RegCloseKey(hKeyIcon);
    }

    // 5. Notify Windows Shell
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
    return true;
#else
    return false;
#endif
}

} // namespace Trisuka::Core
