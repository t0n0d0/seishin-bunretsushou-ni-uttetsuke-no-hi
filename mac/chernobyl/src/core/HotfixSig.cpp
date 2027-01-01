#define __ASSERT_MACROS_DEFINE_VERSIONS_WITHOUT_UNDERSCORES 0
#include "HotfixSig.h"
#ifdef Q_OS_MACOS
#include <Security/Security.h>
#endif
#ifdef Q_OS_LINUX
#include <openssl/core_names.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/params.h>
#endif

namespace HotfixSig {

// 공개 열쇠(X9.63: 04||X||Y). 비밀 열쇠는 ~/.config/hanishiki/hotfix_signing_key.pem 에만 있다 —
//   tools/hotfix_publish.py --genkey 가 만들고 이 값을 알려 준다. 열쇠를 바꾸면 여기도 바꿔 새 판을 낸다.
static const char kPublicKeyHex[] = "04f8c1e53e0edc1919699ff3da0bbacc624b1f0c19439595b0d70fd8e3f3f7538ef4dcf5436ead250edf0a4d5f3d74d17d9d84c00f2f7d7adf3ec48f26e26b85d9";

bool verify(const QByteArray &message, const QByteArray &derSignature)
{
#ifdef Q_OS_MACOS
    if (message.isEmpty() || derSignature.isEmpty() || derSignature.size() > 256) return false;
    const QByteArray pub = QByteArray::fromHex(kPublicKeyHex);
    if (pub.size() != 65) return false;

    CFMutableDictionaryRef attrs = CFDictionaryCreateMutable(nullptr, 0, &kCFTypeDictionaryKeyCallBacks,
                                                             &kCFTypeDictionaryValueCallBacks);
    CFDictionarySetValue(attrs, kSecAttrKeyType, kSecAttrKeyTypeECSECPrimeRandom);
    CFDictionarySetValue(attrs, kSecAttrKeyClass, kSecAttrKeyClassPublic);
    int bits = 256;
    CFNumberRef nbits = CFNumberCreate(nullptr, kCFNumberIntType, &bits);
    CFDictionarySetValue(attrs, kSecAttrKeySizeInBits, nbits);

    CFDataRef keyData = CFDataCreate(nullptr, reinterpret_cast<const UInt8 *>(pub.constData()), pub.size());
    CFErrorRef err = nullptr;
    SecKeyRef key = SecKeyCreateWithData(keyData, attrs, &err);
    bool ok = false;
    if (key) {
        CFDataRef msg = CFDataCreate(nullptr, reinterpret_cast<const UInt8 *>(message.constData()), message.size());
        CFDataRef sig = CFDataCreate(nullptr, reinterpret_cast<const UInt8 *>(derSignature.constData()), derSignature.size());
        CFErrorRef verr = nullptr;
        ok = SecKeyVerifySignature(key, kSecKeyAlgorithmECDSASignatureMessageX962SHA256, msg, sig, &verr);
        if (verr) CFRelease(verr);
        CFRelease(msg); CFRelease(sig); CFRelease(key);
    }
    if (err) CFRelease(err);
    CFRelease(keyData); CFRelease(nbits); CFRelease(attrs);
    return ok;
#elif defined(Q_OS_LINUX)
    // 우분투 — OpenSSL 3(libcrypto). 맥 갈래가 받는 것과 똑같은 것만 받는다: P-256 공개 열쇠(X9.63 65바이트) · SHA-256 ·
    //   DER 로 적은 ECDSA 서명. 꼬리가 붙었거나 r||s 를 그대로 이은 것은 OpenSSL 이 거절한다(다시 DER 로 적어 글자 그대로 견준다).
    //   맞다(1)만 참이다 — 틀림(0)과 오류(음수)를 가르지 않고 모두 거짓이다.
    if (message.isEmpty() || derSignature.isEmpty() || derSignature.size() > 256) return false;
    QByteArray pub = QByteArray::fromHex(kPublicKeyHex);
    if (pub.size() != 65) return false;

    char group[] = "prime256v1";
    const OSSL_PARAM params[] = {
        OSSL_PARAM_construct_utf8_string(OSSL_PKEY_PARAM_GROUP_NAME, group, 0),
        OSSL_PARAM_construct_octet_string(OSSL_PKEY_PARAM_PUB_KEY, pub.data(), size_t(pub.size())),
        OSSL_PARAM_construct_end()};
    bool ok = false;
    EVP_PKEY *key = nullptr;
    EVP_PKEY_CTX *kc = EVP_PKEY_CTX_new_from_name(nullptr, "EC", nullptr);
    if (kc && EVP_PKEY_fromdata_init(kc) == 1
        && EVP_PKEY_fromdata(kc, &key, EVP_PKEY_PUBLIC_KEY, const_cast<OSSL_PARAM *>(params)) == 1 && key) {
        if (EVP_MD_CTX *md = EVP_MD_CTX_new()) {
            ok = EVP_DigestVerifyInit(md, nullptr, EVP_sha256(), nullptr, key) == 1
                 && EVP_DigestVerify(md, reinterpret_cast<const unsigned char *>(derSignature.constData()), size_t(derSignature.size()),
                                     reinterpret_cast<const unsigned char *>(message.constData()), size_t(message.size())) == 1;
            EVP_MD_CTX_free(md);
        }
    }
    EVP_PKEY_free(key);
    EVP_PKEY_CTX_free(kc);
    ERR_clear_error();      // 남은 오류가 이 스레드의 다음 TLS 연결의 까닭으로 읽히지 않게
    return ok;
#else
    Q_UNUSED(message); Q_UNUSED(derSignature);
    return false;
#endif
}

} // namespace HotfixSig
