// sherpa-onnx 的 C 接口不接 C++ 异常。录音太长等情况下 onnxruntime 抛出异常会直接让程序退出，
// 这里接住它，只让这一次识别失败。
// Command Line Tools 下找不到 C++ 标准库头文件，所以只用 C 头文件和 catch (...)。
#include "SherpaSafe.h"

#include <stdio.h>

#include "../../Vendor/include/c-api.h"

extern "C" int AiEarSafeDecodeOfflineStream(const void *recognizer, const void *stream, char *message, size_t size) {
    try {
        SherpaOnnxDecodeOfflineStream(static_cast<const SherpaOnnxOfflineRecognizer *>(recognizer),
                                      static_cast<const SherpaOnnxOfflineStream *>(stream));
        return 1;
    } catch (...) {
        if (message && size > 0) snprintf(message, size, "识别引擎抛出异常");
    }
    return 0;
}
