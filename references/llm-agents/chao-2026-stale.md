---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: chao-2026-stale
title: "STALE: Can LLM Agents Know When Their Memories Are No Longer Valid?"
url: https://arxiv.org/abs/2605.06527
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Chao"
  - "Bai"
  - "Sheng"
  - "Li"
  - "Sun"
year: 2026
tags:
  - reference
  - llm-agents
  - agent-memory
subject:
  - "[[agent-memory]]"
  - "[[memory-invalidation]]"
uses:
  - "[[large-language-model]]"
cites:
  - "[[chhikara-2025-mem0]]"
  - "[[rasmussen-2025-zep-temporal-kg]]"
  - "[[xu-2025-a-mem]]"
---

명시적 부정 없이 이후 관찰이 기존 기억을 무효화하는 암묵적 충돌 벤치마크(시나리오 400건, 질의 1,200건). 최고 모델도 전체 정확도 55.2%(§4.2) — 에이전트가 낡은 사실을 스스로 무효화하리라 가정하면 위험하며, 쓰기 시점의 명시적 상태 판정이 필요.

[원문](https://arxiv.org/abs/2605.06527)

주제 근거(원문): "a later observation invalidates an earlier memory without explicit negation"
