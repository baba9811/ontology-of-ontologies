---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: wardenga-2025-data-shapes-llm-context
title: "Leveraging Data Shapes in Large Language Model Contexts for Question Answering on Public and Private Knowledge Graphs"
url: https://ceur-ws.org/Vol-4094/paper1.pdf
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Wardenga"
  - "Käfer"
year: 2025
tags:
  - reference
  - llm-agents
  - sparql
subject:
  - "[[kg-question-answering]]"
uses:
  - "[[sparql]]"
  - "[[shacl]]"
  - "[[large-language-model]]"
  - "[[rdflib-tool]]"
  - "[[rdf]]"
cites:
  - "[[vrandecic-2014-wikidata]]"
  - "[[w3c-shacl]]"
---

KG 에서 추출한 ShEx·SHACL 데이터 셰이프를 프롬프트 맥락에 넣어 SPARQL 생성 정확도를 높이는 파이프라인(Text2SPARQL 챌린지).
비공개 기업 KG(CK25) 중앙값 F1 0 → 0.28(§5.3, 모델 3종 각 1회). ShEx 가 SHACL 보다 중앙값 약간 높음(§5.1).

[원문](https://ceur-ws.org/Vol-4094/paper1.pdf) — CEUR 워크숍 논문.

사용 근거(원문): "Large Language Models can generate SPARQL queries from natural language questions" · "configurable in the artifact settings of this works software and supports both SHACL and ShEx formats" · "including but not limited to rdflib for RDF graph manipulation"
