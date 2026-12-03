---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: snytko-2026-shacl-in-the-loop
title: "SHACL-in-the-Loop: Enhancing Structural Conformance in Agentic Knowledge Graph Construction"
url: https://ceur-ws.org/Vol-4335/paper3.pdf
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Snytko"
  - "Jakhar"
  - "Çelebi"
year: 2026
tags:
  - reference
  - llm-agents
  - kg-quality
subject:
  - "[[kg-construction]]"
  - "[[kg-validation]]"
uses:
  - "[[shacl]]"
  - "[[large-language-model]]"
cites:
  - "[[pan-2024-unifying-llm-kg-roadmap]]"
---

SHACL 검증 결과를 에이전트 생성 루프에 되먹이는 탐색적 아키텍처(NLP4KGC, ISWC 2026 워크숍). 논리 불일치 ABox 24개에서 5개로 감소(§3.1) — 남은 5건은 속성 체인·규칙을 평가하지 않는 SHACL 의 표현력 한계. 비용은 반복 중앙값 1회에서 5회, 문서당 토큰 16,855에서 79,684(§3.4).

[원문](https://ceur-ws.org/Vol-4335/paper3.pdf)

사용 근거(원문): "uses Shapes Constraint Language (SHACL) validation as iterative feedback during agentic graph generation"
