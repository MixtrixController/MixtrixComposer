#pragma once

#include <QString>

namespace Trisuka::Core {

class FileAssociation {
public:
    // Registers .tcp file extension in Windows HKCU registry
    static bool registerTcpAssociation(const QString& customExePath = "");
};

} // namespace Trisuka::Core
