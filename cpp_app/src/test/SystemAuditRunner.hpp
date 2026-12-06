#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

namespace Trisuka::Test {

struct TestResult {
    QString category;
    QString testName;
    bool passed = false;
    QString details;
    qint64 durationMs = 0;
};

class SystemAuditRunner {
public:
    static QVector<TestResult> runFullSystemAudit();
    static QString generateAuditReport(const QVector<TestResult>& results);
    static bool saveAuditReport(const QString& filePath, const QString& reportText);
};

} // namespace Trisuka::Test
