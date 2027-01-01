#pragma once

#include <QList>
#include <QString>
#include <QStringList>
#include <QVariantList>
#include <QColor>
#include <functional>

namespace QXlsx {
class Document;
class Format;
}

class ExcelWriter
{
public:
    ExcelWriter();
    ~ExcelWriter();

    void createSheet(const QString &name);
    void selectSheet(const QString &name);

    // Write data
    void writeHeader(const QStringList &headers, const QColor &bgColor = QColor("#d97757"),
                     const QColor &textColor = QColor(Qt::white));
    void writeRow(int row, const QStringList &values);
    void writeRow(int row, const QStringList &values, const QColor &bgColor);

    // 글자 칸 하나 — 글은 글 그대로 적는다(주소 · 수식으로 바꾸지 않는다). 주소 하나만 든 칸만 누르면 열리는 링크로 단다.
    //   links = 이 문서에 이제까지 단 링크 수(엑셀은 시트 하나에 65,530개까지만 받는다 — 넘으면 글자로만 적는다)
    static void writeText(QXlsx::Document &doc, int row, int col, const QString &value,
                          const QXlsx::Format *fmt = nullptr, int *links = nullptr);
    // 옛 판(2026-12 까지)이 망가뜨려 적은 칸을 고친다 — 고쳤으면 true. fresh = 같은 글을 다시 받아 만든 온전한 줄
    static bool mendRow(QStringList &old, const QStringList &fresh);
    static bool mendCell(QString &old, const QString &fresh);
    // 이 글을 칸에 적고 되읽으면 나올 글 — 되읽은 줄과 견줄 때
    static QString asStored(const QString &v);
    // 옛 판이 앞의 cut 글자만 적은 칸 — 다시 받은 온전한 글로 바꾼다
    static bool mendCut(QString &old, const QString &fresh, int cut);
    // 주소 여럿을 줄바꿈으로 이은 칸 — 옛 판은 줄바꿈을 '%0A' 로 적었다. 다시 받지 않아도 되돌릴 수 있다
    static QString mendLinkList(const QString &old);

    // 전에 저장한 표를 이어 쓰려고 읽는다 — 머리줄(1행)과 첫 칸이 빈 줄은 뺀다. 파일이 없으면 빈 표.
    //   ★ 있는데 읽지 못하는 파일(쓰다 끊김 · 깨짐)은 옆 이름으로 옮겨 둔다(setAside). QXlsx 는 읽지 못해도 빈 시트를 주어, 그대로 이어
    //     쓰면 그 대상의 기록이 이번 판의 줄로 바뀌었다. 옮기지도 못하면 safe = false — 그때는 그 이름에 쓰지 않는다
    struct OldTable { QList<QStringList> rows; bool safe = true; QString setAside; };
    static OldTable takeOldTable(const QString &path, int columns, const QString &sheet = QString());

    // Styling
    void setColumnWidth(int col, double width);
    void autoFitColumns(const QStringList &headers);

    // Save
    bool save(const QString &filePath);
    // 남이 만든 문서도 같은 방식으로 — 숨은 짧은 이름에 다 쓴 뒤 바꿔 끼운다(덮어 바꾸지 못하는 네트워크 볼륨이면 지우고 바꾼다)
    static bool saveDocument(QXlsx::Document &doc, const QString &filePath);
    // 저장에 실패하면 부르는 것(앱이 화면 기록으로 잇는다) — 부르는 쪽 대부분이 반환값을 보지 않아 실패가 묻혔다
    static void setSaveFailureHook(std::function<void(const QString &path, const QString &why)> hook);
    // 끝까지 다 쓴 xlsx(zip)인가 — 끝 표시(EOCD)가 제자리(파일 끝 · 가운데 목록 바로 뒤)에 있는가
    static bool xlsxWrittenToEnd(const QString &path);
    // ★ 시험 전용 — 숨은 이름에 다 쓴 뒤 · 다 썼는지 보기 전에 부른다(단위 시험이 잘린 파일을 흉내 낸다). 앱은 쓰지 않는다.
    static void setAfterWriteHookForTest(std::function<void(const QString &tmpPath)> hook);

private:
    QXlsx::Document *m_doc;
    int m_currentRow = 1;
    int m_links = 0;
};
