#ifndef AIEAR_SHERPA_SAFE_H
#define AIEAR_SHERPA_SAFE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/// 调用 SherpaOnnxDecodeOfflineStream，并接住 onnxruntime 抛出的 C++ 异常。
/// recognizer、stream 分别是 SherpaOnnxOfflineRecognizer 和 SherpaOnnxOfflineStream 指针。
/// 成功返回 1。失败返回 0，并把错误信息写进 message（最多 size 字节，以 0 结尾）。
int AiEarSafeDecodeOfflineStream(const void *recognizer, const void *stream, char *message, size_t size);

#ifdef __cplusplus
}
#endif

#endif
