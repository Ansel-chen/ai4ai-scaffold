# Qwen API实际准入：2026-11-02

> **Public-repository note.** Original lab report; numbers unchanged. Private paths are not included. Raw requests and credentials are withheld.

凭据从本地.env的Qwen_api_key读取，不复制密钥、Authorization请求头或.env内容。查询及四次生成只访问百炼官方北京域名，不跟随重定向。

## 已实际验证

| 模型 | HTTP | 非思考响应 | 输出结束 | 输入/输出tokens |
|---|---:|---|---|---:|
| qwen3.5-27b | 200 | OK | stop | 17/2 |
| qwen3.5-35b-a3b | 200 | OK | stop | 17/1 |
| qwen3.5-122b-a10b | 200 | OK | stop | 17/1 |

27B另通过thinking=true、流式SSE、Function Calling请求，返回probe_add参数a=2,b=3；未执行函数或发下一轮请求。收到[DONE]和完整usage：294输入、99输出，其中59 reasoning、40 text。没有输出内部思考文本到回答中。

四次生成合计345输入、103输出、448总tokens；账单金额未查询/核销。只证明小请求的实际可用性，不等于正式Builder的大上下文/长输出/工具循环已准入。

## 预算口径注意

27B思考探针max_tokens=64但completion_tokens=99（59 reasoning+40 text）。实际text40未超64；该API把思考与回答的限额分开，不能直接假定max_tokens与本地vLLM的总生成cap同义。正式构建需冻结thinking_budget、回答cap、完整usage和总预算。

参考：[官方Chat参数](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)、[思考模式](https://help.aliyun.com/zh/model-studio/deep-thinking)。

## 目录发现与实际权限分开

GET兼容模型列表返回HTTP200、184个ID，包含文本、图像、音频、embedding等，以及不同供应方入口；不能称184个大语言模型都已实际调用成功。完整原响应见beijing-model-list.json。除上面3个模型外，本轮未逐个生成验证。

### 其他已列出、未生成验证的相关ID

- qwen3.8-omni-flash-realtime
- qwen3.8-omni-flash
- qwen3.8-livetranslate-flash-realtime
- glm-5.3
- deepseek-v4.1-flash
- qwen3.8-max-0902
- qwen3.7-text-embedding-flash
- qwen3.7-text-rerank
- qwen3.8-flash
- kimi-k3
- qwen3.8-27b
- qwen3.8-2.4t-a95b
- qwen3.8-max
- qwen3.7-flash-2026-07-15
- qwen3.7-flash
- qwen3.7-text-embedding
- qwen3.7-max-2026-06-08
- qwen3.5-ocr
- qwen3.7-plus-2026-05-26
- qwen3.7-plus
- qwen3.7-max-2026-05-17
- qwen3.7-max-preview
- qwen3.7-max-2026-05-20
- qwen3.7-max
- qwen3.5-livetranslate-flash-realtime-2026-05-19
- qwen3.5-livetranslate-flash-realtime
- qwen3.5-plus-2026-04-20
- qwen3.6-27b
- qwen3.6-35b-a3b
- qwen3.6-flash-2026-04-16
- qwen3.6-flash
- qwen3.5-omni-plus-realtime-2026-03-15
- qwen3.5-omni-plus-realtime
- qwen3.5-omni-plus-2026-03-15
- qwen3.5-omni-plus
- qwen3.5-omni-flash-realtime-2026-03-15
- qwen3.5-omni-flash-realtime
- qwen3.5-omni-flash-2026-03-15
- qwen3.5-omni-flash
- qwen3.6-plus-2026-04-02
- qwen3.6-plus
- qwen3.5-flash-2026-02-23
- qwen3.5-flash
- qwen3.5-397b-a17b
- qwen3.5-plus-2026-02-15
- qwen3.5-plus
- qwen3-coder-flash
- qwen-plus
- qwen-max

## 全部目录ID（仅目录发现）

- antdigital/Ling-3.1-flash
- vanchin/deepseek-v4.1-flash-1017
- qwen-audio-3.1-realtime-flash
- cmaas-glm-5.3
- kimi/kimi-k3.1-pro-highspeed
- kimi/kimi-k3.1-pro
- MiniMax/MiniMax-M3.1-Flash
- xiaomi/mimo-v2.6-pro-ultraspeed
- deepseek-v4.1-flash-1017
- cmaas-qwen3.8-flash
- qwen-image-2.1-pro
- qwen3.8-omni-flash-realtime
- stepfun/step-5-preview
- glm-5.3-prime
- ZHIPU/GLM-5.3-FlashX
- vanchin/deepseek-v4.1-flash
- qwen-audio-3.1-realtime-plus
- qwen-mt-uni
- qwen3.8-omni-flash
- qwen3.8-livetranslate-flash-realtime
- kimi/kimi-k2.8-preview
- glm-5.3
- deepseek-v4.1-flash
- qwen3.8-max-0902
- qwen3.7-text-embedding-flash
- qwen3.7-text-rerank
- ZHIPU/GLM-5.3-Flash
- stepfun/step-3.7-flash
- vanchin/deepseek-v4-pro
- unisound/unisound-u2
- vanchin/deepseek-v4-pro-0813
- qwen3.8-flash
- kimi-k3
- qwen3.8-27b
- ZHIPU/GLM-5.3
- deepseek-v4-pro-0813
- qwen3.8-2.4t-a95b
- qwen-image-3.0-pro
- qwen-image-3.0
- qwen3.8-max
- deepseek-v4-flash-0731
- qwen-audio-3.0-asr-flash
- qwen3.7-flash-2026-07-15
- qwen3.7-flash
- kimi/kimi-k3
- qwen3.7-text-embedding
- qwen-audio-3.0-realtime-flash
- qwen-audio-3.0-realtime-plus
- glm-5.2-fast-preview
- kimi/kimi-k2.7-code-highspeed
- MiniMax/MiniMax-M3
- ZHIPU/GLM-5.2
- qwen-image-2.0-pro-2026-06-22
- test-sre-gpu-auto-handle
- fun-asr-flash-2026-06-15
- glm-5.2
- kimi/kimi-k2.7-code
- kimi-k2.7-code
- sre-gpu-auto-handle
- qwen3.7-max-2026-06-08
- qwen3.5-ocr
- qwen3.7-plus-2026-05-26
- qwen3.7-plus
- qwen3.7-max-2026-05-17
- qwen3.7-max-preview
- ZHIPU/GLM-5
- qwen3.7-max-2026-05-20
- qwen3.7-max
- qwen3.5-livetranslate-flash-realtime-2026-05-19
- qwen3.5-livetranslate-flash-realtime
- ZHIPU/GLM-5.1
- kimi/kimi-k2.6
- deepseek-v4-pro
- qwen-image-2.0-pro-2026-04-22
- qwen3.5-plus-2026-04-20
- qwen3.6-27b
- kimi-k2.6
- qwen3.6-35b-a3b
- qwen3.6-flash-2026-04-16
- qwen3.6-flash
- glm-5.1
- vanchin/deepseek-v3.1-terminus
- vanchin/deepseek-v3
- vanchin/deepseek-r1
- vanchin/deepseek-ocr
- vanchin/deepseek-v3.2-think
- qwen3.5-omni-plus-realtime-2026-03-15
- qwen3.5-omni-plus-realtime
- qwen3.5-omni-plus-2026-03-15
- qwen3.5-omni-plus
- qwen3.5-omni-flash-realtime-2026-03-15
- qwen3.5-omni-flash-realtime
- qwen3.5-omni-flash-2026-03-15
- qwen3.5-omni-flash
- qwen3.6-plus-2026-04-02
- qwen3.6-plus
- wan2.7-image-pro
- wan2.7-image
- MiniMax/MiniMax-M2.7
- MiniMax/speech-2.8-hd
- MiniMax/speech-2.8-turbo
- MiniMax/speech-02-turbo
- MiniMax/speech-02-hd
- qwen-deep-research-2025-12-15
- qwen-image-2.0-2026-03-03
- qwen-image-2.0-pro
- qwen-image-2.0-pro-2026-03-03
- qwen-image-2.0
- glm-5
- qwen-flash-character-2026-02-26
- MiniMax-M2.5
- qwen3.5-flash-2026-02-23
- qwen3.5-flash
- qwen3.5-122b-a10b
- qwen3.5-35b-a3b
- qwen3.5-27b
- qwen3.5-397b-a17b
- qwen3.5-plus-2026-02-15
- qwen3.5-plus
- MiniMax/MiniMax-M2.1
- MiniMax/MiniMax-M2.5
- kimi-k2.5
- tongyi-xiaomi-analysis-flash
- tongyi-xiaomi-analysis-pro
- siliconflow/deepseek-v3.2
- siliconflow/deepseek-v3.1-terminus
- siliconflow/deepseek-v3-0324
- siliconflow/deepseek-r1-0528
- qwen-flash-character
- qwen-flash
- z-image-turbo
- qwen3-livetranslate-flash-2025-12-01
- qwen3-livetranslate-flash
- qwen-plus-2025-12-01
- qwen-plus-2025-11-05
- qwen-mt-lite
- qwen-vl-ocr-2025-11-20
- qwen-mt-flash
- gui-plus
- qwen-deep-search-planning
- qwen3-asr-flash-realtime
- qwen3-tts-flash
- qwen3-tts-flash-realtime
- qwen3-omni-flash
- qwen3-omni-flash-realtime-2025-09-15
- qwen3-s2s-flash-realtime-2025-09-22
- qwen-turbo-2024-11-01
- qwen-plus-2025-01-25
- qwen-plus-2025-04-28
- qwen3-coder-flash
- qwen3-vl-plus
- qwen-plus-2025-07-14
- qwen-mt-plus
- deepseek-r1-distill-llama-70b
- deepseek-r1-distill-qwen-1.5b
- qwen1.5-7b-chat
- qwen-vl-ocr
- qwen-coder-plus-1106
- qwen-turbo-0919
- qwen2.5-0.5b-instruct
- qwen2.5-1.5b-instruct
- qwen2.5-math-1.5b-instruct
- qwen-plus-latest
- qwen2-1.5b-instruct
- qwen2-7b-instruct
- qwen2-57b-a14b-instruct
- qwen2-0.5b-instruct
- qwen-long
- qwen1.5-110b-chat
- qwen1.5-0.5b-chat
- qwen-1.8b-chat
- qwen-1.8b-longcontext-chat
- qwen-7b-chat
- qwen-14b-chat
- qwen-72b-chat
- qwen1.5-1.8b-chat
- qwen1.5-72b-chat
- qwen-max-1201
- qwen-max-longcontext
- qwen1.5-14b-chat
- qwen1.5-32b-chat
- qwen-plus
- qwen-max-0107
- qwen-max
