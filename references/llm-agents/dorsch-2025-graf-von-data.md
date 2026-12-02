---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: dorsch-2025-graf-von-data
title: "Graf von Data: A Knowledge Graph Question Answering Agent for Organisational Usage"
url: https://ceur-ws.org/Vol-4094/paper3.pdf
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Dorsch"
  - "Henselmann"
  - "Harth"
year: 2025
tags:
  - reference
  - llm-agents
  - sparql
subject:
  - "[[kg-question-answering]]"
uses:
  - "[[sparql]]"
  - "[[large-language-model]]"
  - "[[rdf]]"
  - "[[rdf-schema]]"
---

search·describe·query 3개 행동의 ReAct 로 SPARQL 엔드포인트만으로 질의하는 오픈 웨이트 LLM 에이전트(Text2SPARQL 챌린지, ESWC 2025 공동 개최).
Corporate KG 에서 F1 44.4% 로 최고(§6.1). 오류 분석: 동일 인자 반복 호출 77.5%(31/40), 접두사·URI 이스케이프 파싱 실패 95%(38/40)(§6.3).

[원문](https://ceur-ws.org/Vol-4094/paper3.pdf) — CEUR 워크숍 논문.

사용 근거(원문): "requiring only a SPARQL endpoint with text search capabilities" · "Graph pattern: Subclasses of the focal class. ?subclass rdfs:subClassOf <{uri}>"
