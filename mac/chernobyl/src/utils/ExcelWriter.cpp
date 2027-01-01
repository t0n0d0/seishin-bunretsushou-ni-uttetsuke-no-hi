#include "ExcelWriter.h"
#include "xlsxdocument.h"
#include "xlsxformat.h"
#include "xlsxworksheet.h"
#include <QDateTime>
#include <QFile>
#include <QFileInfo>
#include <QCryptographicHash>
#include <QRegularExpression>
#include <QUrl>
#include <cstdio>

// 엑셀 파일(XML)이 담지 못하는 글자를 뺀다 — 제어 문자(탭 · 줄바꿈은 둔다) · U+FFFE · U+FFFF · 짝 없는 서로게이트.
static QString cellText(const QString &v)
{
    const auto keep = [&v](qsizetype i, qsizetype &len) {
        const QChar c = v[i];
        len = 1;
        if (c.isHighSurrogate()) { const bool pair = i + 1 < v.size() && v[i + 1].isLowSurrogate(); if (pair) len = 2; return pair; }
        if (c.isLowSurrogate()) return false;
        const ushort u = c.unicode();
        return u < 0x20 ? (u == '\t' || u == '\n' || u == '\r') : u < 0xFFFE;
    };
    qsizetype i = 0, len = 1;
    while (i < v.size() && keep(i, len)) i += len;
    if (i >= v.size()) return v;             // 거의 모든 칸 — 그대로
    QString out = v.left(i);
    for (; i < v.size(); i += len) if (keep(i, len)) out += QStringView(v).mid(i, len);
    return out;
}

// 칸 전체가 주소 하나인가 — 그렇고 링크로 달아도 탈이 없으면 그 주소를 준다(아니면 빈 것)
static QUrl loneLink(const QString &v)
{
    if (!v.startsWith(QLatin1String("http")) || v.size() > 2000) return QUrl();   // 엑셀의 주소 한도는 2,079자
    if (!v.startsWith(QLatin1String("https://")) && !v.startsWith(QLatin1String("http://"))) return QUrl();
    for (const QChar c : v) if (c.isSpace() || c.unicode() < 0x20) return QUrl();
    const QUrl u(v);
    if (!u.isValid() || u.host().isEmpty()) return QUrl();
    // QXlsx 는 주소를 '보기 좋은 꼴' 로 풀어 적는다(%20 → 빈칸). 그 꼴에 주소로 쓸 수 없는 글자가 있으면 엑셀이 파일이 망가졌다고 하므로 글자로만 둔다
    for (const QChar c : u.toString())
        if (c.isSpace() || QStringLiteral("\"<>[]`^{}\\|").contains(c)) return QUrl();
    return u;
}

// ★ QXlsx 의 write() 로 글을 적지 않는다(검토 16회차). write() 는 '=' 로 시작하는 글을 수식으로 바꾸고, 글 어딘가에 'mailto:' · 'file://' 가
//   있거나 글이 주소로 시작하면 글 전체를 주소 하나로 보았다 — 주소가 될 수 없으면 칸이 비었고(트윗 본문을 잃었다), 되면 줄바꿈이 '%0A' 로 적혔다.
void ExcelWriter::writeText(QXlsx::Document &doc, int row, int col, const QString &value, const QXlsx::Format *fmt, int *links)
{
    constexpr int kMaxLinks = 65000;
    QXlsx::Worksheet *ws = doc.currentWorksheet();
    if (!ws) return;
    const QString text = cellText(value);
    if (!links || *links < kMaxLinks) {
        const QUrl u = loneLink(text);
        if (!u.isEmpty()) {
            if (links) ++*links;
            ws->writeHyperlink(row, col, u, QXlsx::Format(), text);   // 보이는 글은 받은 주소 그대로
            return;
        }
    }
    ws->writeString(row, col, text, fmt ? *fmt : QXlsx::Format());
}

// 옛 판이 그 글을 어떻게 적었나 — 위 설명의 셈을 그대로 한다. 옛 칸이 이것과 같으면 우리가 망가뜨린 것이다
static QString storedByOldWriter(const QString &v)
{
    static const QRegularExpression kUrl(QStringLiteral("^([fh]tt?ps?://)|(mailto:)|(file://)"));
    if (v.startsWith(QLatin1Char('=')) || !v.contains(kUrl)) return v;
    QString s = QUrl(v).toString();
    if (s.startsWith(QLatin1String("mailto:"))) s.remove(QLatin1String("mailto:"));
    return s;
}

QString ExcelWriter::asStored(const QString &v)
{
    QString s = cellText(v);
    return s.replace(QLatin1String("\r\n"), QLatin1String("\n")).replace(QLatin1Char('\r'), QLatin1Char('\n'));   // XML 은 줄바꿈을 \n 하나로 읽는다
}

bool ExcelWriter::mendCell(QString &old, const QString &fresh)
{
    if (fresh.isEmpty() || old == fresh || old != storedByOldWriter(fresh)) return false;
    old = fresh;
    return true;
}

bool ExcelWriter::mendCut(QString &old, const QString &fresh, int cut)
{
    if (old.size() != cut || fresh.size() <= cut || !fresh.startsWith(old)) return false;
    old = fresh;
    return true;
}

bool ExcelWriter::mendRow(QStringList &old, const QStringList &fresh)
{
    bool any = false;
    for (qsizetype c = 0; c < old.size() && c < fresh.size(); ++c)
        if (mendCell(old[c], fresh[c])) any = true;
    return any;
}

QString ExcelWriter::mendLinkList(const QString &old)
{
    if (!old.startsWith(QLatin1String("http")) || !old.contains(QLatin1String("%0Ahttp"))) return old;
    static const QRegularExpression kBreak(QStringLiteral("%0A(?=https?://)"));
    return QString(old).replace(kBreak, QStringLiteral("\n"));
}

ExcelWriter::ExcelWriter()
    : m_doc(new QXlsx::Document())
{
}

ExcelWriter::~ExcelWriter()
{
    delete m_doc;
}

void ExcelWriter::createSheet(const QString &name)
{
    m_doc->addSheet(name);
    m_currentRow = 1;
}

void ExcelWriter::selectSheet(const QString &name)
{
    m_doc->selectSheet(name);
    m_currentRow = 1;
}

void ExcelWriter::writeHeader(const QStringList &headers, const QColor &bgColor, const QColor &textColor)
{
    QXlsx::Format fmt;
    fmt.setFontBold(true);
    fmt.setFontColor(textColor);
    fmt.setPatternBackgroundColor(bgColor);
    fmt.setFontSize(11);

    for (int col = 0; col < headers.size(); ++col) {
        writeText(*m_doc, 1, col + 1, headers[col], &fmt, &m_links);
    }
    m_currentRow = 2;
}

void ExcelWriter::writeRow(int row, const QStringList &values)
{
    for (int col = 0; col < values.size(); ++col) {
        writeText(*m_doc, row, col + 1, values[col], nullptr, &m_links);
    }
}

void ExcelWriter::writeRow(int row, const QStringList &values, const QColor &bgColor)
{
    QXlsx::Format fmt;
    fmt.setPatternBackgroundColor(bgColor);

    for (int col = 0; col < values.size(); ++col) {
        writeText(*m_doc, row, col + 1, values[col], &fmt, &m_links);
    }
}

ExcelWriter::OldTable ExcelWriter::takeOldTable(const QString &path, int columns, const QString &sheet)
{
    OldTable t;
    const QFileInfo fi(path);
    if (!fi.exists()) return t;
    QXlsx::Document old(path);
    if (!old.isLoadPackage()) {
        const QString aside = QString("%1/%2 (읽지 못한 표 %3).%4").arg(fi.absolutePath(), fi.completeBaseName(),
                                  QDateTime::currentDateTime().toString("yyyyMMdd_HHmmss"), fi.suffix());
        t.safe = QFile::rename(path, aside);
        if (t.safe) t.setAside = aside;
        return t;
    }
    if (!sheet.isEmpty()) old.selectSheet(sheet);
    const int last = old.dimension().lastRow();
    for (int r = 2; r <= last; ++r) {
        QStringList cells;
        for (int col = 1; col <= columns; ++col) cells << old.read(r, col).toString();
        if (!cells[0].trimmed().isEmpty()) t.rows << cells;
    }
    return t;
}

void ExcelWriter::setColumnWidth(int col, double width)
{
    m_doc->setColumnWidth(col, col, width);
}

void ExcelWriter::autoFitColumns(const QStringList &headers)
{
    for (int i = 0; i < headers.size(); ++i) {
        double width = qMax(12.0, static_cast<double>(headers[i].length()) * 1.5);
        setColumnWidth(i + 1, width);
    }
}

bool ExcelWriter::save(const QString &filePath)
{
    return saveDocument(*m_doc, filePath);
}

static std::function<void(const QString &, const QString &)> &saveFailureHook()
{
    static std::function<void(const QString &, const QString &)> h;
    return h;
}

void ExcelWriter::setSaveFailureHook(std::function<void(const QString &path, const QString &why)> hook)
{
    saveFailureHook() = std::move(hook);
}

static bool reportSaveFailure(const QString &path, const QString &why)
{
    if (saveFailureHook()) saveFailureHook()(path, why);
    return false;
}

static std::function<void(const QString &)> &afterWriteHook()
{
    static std::function<void(const QString &)> h;
    return h;
}

void ExcelWriter::setAfterWriteHookForTest(std::function<void(const QString &tmpPath)> hook)
{
    afterWriteHook() = std::move(hook);
}

// zip 의 끝 표시(EOCD)가 제자리에 있는가 — 끝까지 다 쓴 xlsx 에만 있다.
//   표시 네 글자만 찾으면 압축된 내용 안의 우연한 네 바이트에 속을 수 있어, 표시 뒤 길이(22 + 주석)가 파일 끝과 맞고
//   가운데 목록(central directory)이 표시 바로 앞에서 끝나는지까지 본다(QXlsx 가 쓰는 보통 zip — 4GB 넘는 zip64 는 없다).
bool ExcelWriter::xlsxWrittenToEnd(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly) || f.size() < 22) return false;
    const qint64 size = f.size();
    const qint64 tail = qMin<qint64>(size, 22 + 65535);
    if (!f.seek(size - tail)) return false;
    const QByteArray b = f.read(tail);
    if (b.size() != tail) return false;
    const auto u16 = [&](qsizetype o) { return quint32(quint8(b[o])) | (quint32(quint8(b[o + 1])) << 8); };
    const auto u32 = [&](qsizetype o) { return u16(o) | (u16(o + 2) << 16); };
    for (qsizetype i = b.lastIndexOf(QByteArrayLiteral("PK\x05\x06")); i >= 0;
         i = (i > 0) ? b.lastIndexOf(QByteArrayLiteral("PK\x05\x06"), i - 1) : -1) {
        if (i + 22 > b.size()) continue;
        const qint64 eocdPos = size - tail + i;
        if (eocdPos + 22 + qint64(u16(i + 20)) != size) continue;          // 주석 길이까지 더해 파일 끝과 맞아야
        if (qint64(u32(i + 16)) + qint64(u32(i + 12)) != eocdPos) continue;   // 가운데 목록(위치 + 크기)이 표시 바로 앞에서 끝나야
        return true;
    }
    return false;
}

bool ExcelWriter::saveDocument(QXlsx::Document &doc, const QString &filePath)
{
    // ★ 진짜 이름에 바로 쓰지 않는다. 쓰는 도중 앱이 죽으면 반쯤 쓴 xlsx 가 남고, 다음 판의
    //   '기존 파일 + 새 데이터 합치기'(트위터·인스타·디스코드·픽시브)가 그것을 못 읽어 기존 행 0개로
    //   본 뒤 이번 판 행만으로 덮어써 예전 기록을 통째로 잃는다. 같은 폴더의 숨은 짧은 이름에 다 쓴 뒤
    //   한 번에 바꾼다(같은 폴더 rename(2) 는 원자적이다). 이름에 .part 를 붙이지 않는 까닭은
    //   HttpClient::downloadFile 의 같은 자리 설명(255바이트 한계).
    const QFileInfo target(filePath);
    const QString tmp = target.absolutePath() + QStringLiteral("/.xlsx_")
        + QString::fromLatin1(QCryptographicHash::hash(target.fileName().toUtf8(),
                                                       QCryptographicHash::Sha1).toHex().left(20))
        + QStringLiteral(".part");
    QFile::remove(tmp);
    // ★ QXlsx 는 쓰기 실패를 알리지 않는다(savePackage 는 끝에서 늘 true). 디스크가 차서 잘린 파일이 원본을 덮으면,
    //   다음 판이 기존 줄을 0개로 읽고 이번 판 줄만으로 다시 써 그 대상의 엑셀 기록을 통째로 잃는다 — 다 썼는지 보고 바꾼다.
    const bool wrote = doc.saveAs(tmp);
    if (wrote && afterWriteHook()) afterWriteHook()(tmp);
    if (!wrote || !xlsxWrittenToEnd(tmp)) {
        QFile::remove(tmp);
        return reportSaveFailure(filePath, QStringLiteral("끝까지 쓰지 못했습니다(디스크 공간 · 저장 위치를 확인하십시오)"));
    }
    if (std::rename(QFile::encodeName(tmp).constData(), QFile::encodeName(filePath).constData()) == 0)
        return true;
    // rename(2) 로 덮어쓰지 못하는 곳(일부 네트워크 볼륨)은 지우고 바꾼다. 그래도 못 바꾸면 조각은
    // 지우지 않는다 — 원본을 이미 지웠으므로 새 데이터가 남은 유일한 사본이다.
    QFile::remove(filePath);
    if (QFile::rename(tmp, filePath)) return true;
    return reportSaveFailure(filePath, QStringLiteral("새 파일로 바꿔 넣지 못했습니다 — 쓴 내용은 %1 에 있습니다").arg(QFileInfo(tmp).fileName()));
}
