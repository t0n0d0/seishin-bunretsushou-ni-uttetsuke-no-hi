#pragma once
#include <QList>
#include <QString>

// 우분투판 데스크톱 일 — 알림 · 기본 앱으로 열기 · 파일 관리자 · 휴지통 · 출처 적기 · 붙은 디스크 · 잠자기 막기.
//   맥에서 osascript · open · Finder · caffeinate 가 하던 일이다. 셸 명령을 만들지 않고 D-Bus 와 Qt 로 한다 —
//   모은 글이나 파일 이름이 명령줄에 섞일 자리가 없다. 어느 스레드에서 불러도 된다.
//   우분투 빌드에만 들어간다(CMakeLists.txt 의 LINUX_FILES). 부르는 쪽은 #ifdef Q_OS_LINUX 안에서 쓴다.
namespace LinuxDesktop {

// 시스템 알림. 환경 변수 HANISHIKI_NO_NOTIFICATION 이 있으면 띄우지 않고 true(점검용 — 맥판과 같은 약속)
bool notify(const QString &title, const QString &body);

// 파일 · 폴더 · 주소를 기본 앱으로 연다. 없는 파일이면 false
bool openPath(const QString &path);

// 파일 관리자에서 그 파일을 고른 채로 보인다(맥의 'Finder 에서 보기'). 파일이 이미 없으면 남아 있는 위 폴더를 연다
bool reveal(const QString &path);

// 휴지통으로 — 다른 디스크의 파일은 그 디스크의 휴지통으로 간다. inTrash = 휴지통 안의 자리. 휴지통이 없는 곳(네트워크 폴더)이면 false
bool moveToTrash(const QString &path, QString *inTrash = nullptr);

// 받은 곳 주소 · 메모를 파일의 확장 속성(user.xdg.origin.url · user.xdg.comment)에 적는다. 빈 값은 건너뛴다.
//   속성을 못 받는 디스크(FAT · exFAT …)면 false
bool setFileOrigin(const QString &path, const QString &url, const QString &comment);

// 사용자가 붙인 디스크와 공유 폴더 — /media/<사용자> · /run/media/<사용자> · /mnt · 파일 앱의 서버(gvfs) · 그 밖에 붙인 네트워크 폴더
struct Mount { QString name, path, fsType; bool network = false; };
QList<Mount> mounts();

// 붙였다 떼는 자리인가 — 글자로 본다. 디스크가 빠져 있어도 /media/<사용자>/<이름>/… 은 true(내장 디스크에 새로 만들지 않으려고)
bool onRemovable(const QString &path);

// 잠자기를 막는다. display = 화면도 켜 둔다. 여러 번 불러도 하나만 든다(마지막 값으로 바꿔 쥔다). 막지 못했으면 false
bool holdAwake(const QString &why, bool display);
void releaseAwake();

// 켤 때 한 번 — 데스크톱이 이미 어두운 스타일이면 Qt 도 그렇게 알게 한다. QApplication 다음 · 첫 창 앞에서, 본 스레드에서만 부른다
void settleStyle();

} // namespace LinuxDesktop
