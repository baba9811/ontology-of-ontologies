---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: kinjo-2026-togomcp
title: "TogoMCP: natural language querying of life-science knowledge graphs via schema-guided LLMs and the Model Context Protocol"
url: https://academic.oup.com/database/article/doi/10.1093/database/baag042/8741313
tier: peer-reviewed
verified: true
checked: 2026-12-02
authors:
  - "Kinjo"
  - "Yamamoto"
  - "Bustamante-Larriet"
  - "Labra-Gayo"
  - "Fujisawa"
year: 2026
doi: 10.1093/database/baag042
tags:
  - reference
  - llm-agents
  - sparql
subject:
  - "[[kg-question-answering]]"
uses:
  - "[[mcp]]"
  - "[[sparql]]"
  - "[[rdf]]"
  - "[[large-language-model]]"
cites:
  - "[[pan-2024-unifying-llm-kg-roadmap]]"
  - "[[smeros-2026-sparql-llm]]"
  - "[[w3c-rdf-1-1-concepts]]"
  - "[[w3c-sparql-1-1-query]]"
  - "[[wilkinson-2016-fair-principles]]"
---

생명과학 KG 를 MCP 와 스키마 안내 파일(MIE)로 질의하는 시스템(Database 2026). 질문 50개, 점수 4~20.
MIE 제거 시 평균 점수 Δ=+0.50 감소, 양측 Wilcoxon P=.067(경계 비유의), 90% 부트스트랩 CI [+0.04, +0.94] — 스키마 맥락이 최대 한계 기여(결과 'Ablation study' 절).

[원문](https://academic.oup.com/database/article/doi/10.1093/database/baag042/8741313) · [DOI](https://doi.org/10.1093/database/baag042)

사용 근거(원문): "orchestrating specialized tools via the Model Context Protocol (MCP)" · "translate natural-language questions into executable SPARQL" · "database-specific RDF schemas"
