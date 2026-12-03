---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: vigani-2026-provenance-aware-agentic-kg-augmentation
title: "A Provenance-Aware Agentic Framework for Knowledge Graph Augmentation Using RDF 1.2 and SHACL"
url: https://ceur-ws.org/Vol-4313/glow-paper9.pdf
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Vigani"
  - "Larriet"
  - "Hosseini-Kivanani"
  - "Gayo"
  - "Rula"
year: 2026
tags:
  - reference
  - llm-agents
  - provenance
subject:
  - "[[kg-construction]]"
  - "[[provenance-tracking]]"
  - "[[kg-validation]]"
uses:
  - "[[rdf]]"
  - "[[shacl]]"
  - "[[mcp]]"
  - "[[rudof-mcp-tool]]"
  - "[[sparql]]"
  - "[[prov-o]]"
  - "[[large-language-model]]"
  - "[[turtle]]"
cites:
  - "[[pan-2024-unifying-llm-kg-roadmap]]"
  - "[[w3c-prov-o]]"
  - "[[w3c-rdf-1-2-concepts]]"
  - "[[w3c-shacl]]"
---

LLM 이 MCP 로 rudof 에 연결해 RDF 1.2 주석 문장을 생성하고 SHACL 검증 피드백으로 재작성하는 파일럿(GLOW, ISWC 2026 워크숍). 생성 모델·출처 문서·검증 방법을 reifier 주석으로 기록하고 `sh:reificationRequired` 로 출처 주석을 의무화(§3.2, §4.1) — 온톨로지에 없는 개념은 비단언 트리플로 보관(§3.4). 음식 6종 소규모 예시이며 첫 검증에서 통과해 재작성 분기는 실행되지 않음(§4.2).

[원문](https://ceur-ws.org/Vol-4313/glow-paper9.pdf)

사용 근거(원문): "generate RDF 1.2 annotated statements" · "use SHACL validation to iteratively correct candidate assertions before integration" · "an LLM interacts with a semantic backend through the Model Context Protocol (MCP)" · "rudof is exposed to the LLM through rudof_mcp, an MCP server" · "execute_sparql_query supports SELECT, CONSTRUCT, ASK, and DESCRIBE queries" · "this metadata reuses established provenance vocabularies such as PROV-O" · "writes the emitted Turtle graph"
