---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: saeedizade-2024-navigating-ontology-development-llm
title: "Navigating Ontology Development with Large Language Models"
url: "https://doi.org/10.1007/978-3-031-60626-7_8"
tier: peer-reviewed
verified: true
checked: 2026-12-04
authors:
  - "Saeedizade"
  - "Blomqvist"
year: 2024
doi: 10.1007/978-3-031-60626-7_8
tags:
  - reference
  - llm-agents
  - ontology-engineering
subject:
  - "[[ontology-generation]]"
  - "[[ontology-evaluation]]"
uses:
  - "[[large-language-model]]"
  - "[[competency-question]]"
  - "[[turtle]]"
  - "[[sparql]]"
cites:
  - "[[babaei-giglou-2023-llms4ol]]"
  - "[[hertling-2023-olala]]"
  - "[[poveda-villalon-2022-lot]]"
---

LLM 의 요구사항 → OWL 온톨로지 제안 능력을 프롬프트 기법별로 비교한 ESWC 2024 논문(LNCS 14664, pp. 143–161).
GPT-4 만 충분한 품질의 제안 생성, CQbyCQ 는 속성·재진술(reification)에 강하고 제약(restriction)에 약함(§4, Table 1).

[원문](https://doi.org/10.1007/978-3-031-60626-7_8) · [저자본 PDF](https://2024.eswc-conferences.org/wp-content/uploads/2024/04/146640137.pdf) — Springer 페이지는 초록·참고문헌만 공개. §4·Table 1 요약과 사용 근거는 저자본 PDF 기준.

주제 근거(원문): "This study investigates the capability of Large Language Models (LLMs) to generate OWL ontologies directly from ontological requirements"

사용 근거(원문): "Our investigation primarily centres on the ability of LLMs to leverage these ontology stories, as well as the CQs derived from them" · "OWL has several possible syntaxes, while we have chosen to work with Turtle in this study" · "We assess this by determining whether a SPARQL query can be written, representing each CQ"
