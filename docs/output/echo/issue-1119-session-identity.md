# 会话身份落地三问

版本锚: 理论=s5确定性五元组-v1，架构=dsh-memory-0.12.0，本投影=issue-1119-session-identity

## 1 解决什么问题
会话重启后身份漂移、首句被 UUID 替代。

## 2 凭什么可信
`session-identity.test.ts` 的 8 项用例验多帧重建、并发隔离及失败补写；S1 验 Unicode 对拍。

## 3 怎么用一次
开启 MDCG_SESSION5，安装解压依赖；同一日志重新解析，核对 s5 不变。缺首句则暂停，不合并旧桶。
