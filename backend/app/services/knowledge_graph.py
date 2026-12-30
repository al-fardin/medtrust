from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any
import networkx as nx
from app.services.formulary import load_json_data


def _nid(kind: str, label: str) -> str:
    slug = "".join(c if c.isalnum() else "_" for c in label.strip().lower()).strip("_")
    return f"{kind}:{slug}"


class ClinicalKnowledgeGraph:
    def _upsert_node(
        self,
        conn: sqlite3.Connection,
        node_id: str,
        node_type: str,
        label: str,
        trust_level: str = "curated",
        patient_id: str | None = None,
        props: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO graph_nodes (node_id, node_type, label, trust_level, patient_id, props_json)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(node_id) DO UPDATE SET
                   label = excluded.label,
                   props_json = excluded.props_json""",
            (node_id, node_type, label, trust_level, patient_id, json.dumps(props or {})),
        )

    def _upsert_edge(
        self,
        conn: sqlite3.Connection,
        source_id: str,
        target_id: str,
        relation: str,
        trust_level: str = "curated",
        patient_id: str | None = None,
        props: dict[str, Any] | None = None,
    ) -> None:
        edge_id = f"{source_id}|{relation}|{target_id}|{patient_id or 'global'}"
        conn.execute(
            """INSERT INTO graph_edges (id, source_id, target_id, relation, trust_level, patient_id, props_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET props_json = excluded.props_json""",
            (edge_id, source_id, target_id, relation, trust_level, patient_id, json.dumps(props or {})),
        )

    def sync_from_seed(self, conn: sqlite3.Connection) -> None:
        brands = load_json_data("brands_fdc.json")["brands"]
        interactions = load_json_data("interactions.json")
        contra = load_json_data("contraindications.json")
        timing = load_json_data("timing_rules.json")

        for b in brands:
            b_id = _nid("brand", b["brand"])
            self._upsert_node(conn, b_id, "BrandDrug", b["brand"], "curated")
            for ing in b.get("ingredients", []):
                g_id = _nid("generic", ing["generic"])
                c_id = _nid("class", ing["drug_class"])
                self._upsert_node(conn, g_id, "GenericDrug", ing["generic"], "curated")
                self._upsert_node(conn, c_id, "DrugClass", ing["drug_class"], "curated")
                self._upsert_edge(conn, b_id, g_id, "CONTAINS_INGREDIENT", "curated")
                self._upsert_edge(conn, g_id, c_id, "BELONGS_TO_CLASS", "curated")
                for eff in b.get("common_side_effects", []):
                    e_id = _nid("side_effect", eff)
                    self._upsert_node(conn, e_id, "SideEffect", eff, "curated")
                    self._upsert_edge(conn, g_id, e_id, "MAY_CAUSE", "curated")

        for ddi in interactions["drug_drug"]:
            a_id = _nid("generic" if ddi["a_type"] == "generic" else "class", ddi["a_value"])
            b_id = _nid("generic" if ddi["b_type"] == "generic" else "class", ddi["b_value"])
            self._upsert_node(conn, a_id, "GenericDrug" if ddi["a_type"] == "generic" else "DrugClass", ddi["a_value"], "curated")
            self._upsert_node(conn, b_id, "GenericDrug" if ddi["b_type"] == "generic" else "DrugClass", ddi["b_value"], "curated")
            props = {"severity": ddi["severity"], "title": ddi["title"], "citation": ddi["citation"]}
            self._upsert_edge(conn, a_id, b_id, "INTERACTS_WITH", "curated", props=props)
            self._upsert_edge(conn, b_id, a_id, "INTERACTS_WITH", "curated", props=props)

        for df in interactions["drug_food"]:
            d_id = _nid("generic" if df["target_type"] == "generic" else "class", df["target_value"])
            f_id = _nid("food", df["food_factor"])
            self._upsert_node(conn, f_id, "FoodFactor", df["food_factor"], "curated")
            self._upsert_edge(conn, d_id, f_id, "AVOID_FOOD", "curated", props={"guidance": df["guidance"], "citation": df["citation"]})

        for dl in contra["drug_lab"]:
            d_id = _nid("generic" if dl["drug_type"] == "generic" else "class", dl["drug_value"])
            l_id = _nid("biomarker", dl["biomarker_code"])
            self._upsert_node(conn, l_id, "Biomarker", dl["biomarker_code"], "curated")
            self._upsert_edge(
                conn,
                d_id,
                l_id,
                "CONTRAINDICATED_WITH",
                "curated",
                props={"threshold": f"{dl['operator']}{dl['threshold']}", "title": dl["title"], "citation": dl["citation"]},
            )

        for preg in contra["population_gates"]["pregnancy_high_risk"]:
            d_id = _nid("generic" if preg["drug_type"] == "generic" else "class", preg["drug_value"])
            p_flag = _nid("condition", "Pregnancy")
            self._upsert_node(conn, p_flag, "PopulationGate", "Pregnancy", "curated")
            self._upsert_edge(conn, d_id, p_flag, "CONTRAINDICATED_WITH", "curated", props={"title": preg["title"], "citation": preg["citation"]})

        for tr in timing["drug_rules"]:
            d_id = _nid("generic" if tr["match_type"] == "generic" else "class", tr["match_value"])
            t_id = _nid("timing", tr["preferred_slot"])
            self._upsert_node(conn, t_id, "TimingRule", tr["preferred_slot"], "curated", props={"meal_note": tr["meal_note"]})
            self._upsert_edge(conn, d_id, t_id, "HAS_TIMING_RULE", "curated", props={"rationale": tr["rationale"], "citation": tr["citation"]})

        conn.commit()

    def sync_patient_records(self, conn: sqlite3.Connection, patient_id: str) -> None:
        # Clear previous patient-scoped edges/nodes and rebuild cleanly
        conn.execute("DELETE FROM graph_edges WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM graph_nodes WHERE patient_id = ?", (patient_id,))

        p_row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not p_row:
            conn.commit()
            return

        p_nid = f"patient:{patient_id}"
        self._upsert_node(conn, p_nid, "Patient", p_row["name"], "patient_verified", patient_id=patient_id)

        for cond in json.loads(p_row["chronic_conditions"] or "[]"):
            c_nid = _nid("condition", cond)
            # Shared clinical taxonomy node stays global (patient_id=None); only the edge is patient-scoped
            self._upsert_node(conn, c_nid, "Condition", cond, "patient_verified", patient_id=None)
            self._upsert_edge(conn, p_nid, c_nid, "HAS_CONDITION", "patient_verified", patient_id=patient_id)

        meds = conn.execute(
            "SELECT * FROM medications WHERE patient_id = ? AND verified = 1", (patient_id,)
        ).fetchall()
        for m in meds:
            rel = "TAKES_ACTIVE" if m["status"] == "active" else "TOOK_HISTORICAL"
            b_nid = _nid("brand", m["brand_name"])
            self._upsert_node(conn, b_nid, "BrandDrug", m["brand_name"], "patient_verified")
            self._upsert_edge(conn, p_nid, b_nid, rel, "patient_verified", patient_id=patient_id, props={"strength": m["strength_label"]})
            ings = conn.execute("SELECT * FROM medication_ingredients WHERE medication_id = ?", (m["id"],)).fetchall()
            for ing in ings:
                g_nid = _nid("generic", ing["generic_name"])
                c_nid = _nid("class", ing["drug_class"])
                self._upsert_node(conn, g_nid, "GenericDrug", ing["generic_name"], "patient_verified")
                self._upsert_node(conn, c_nid, "DrugClass", ing["drug_class"], "patient_verified")
                self._upsert_edge(conn, b_nid, g_nid, "CONTAINS_INGREDIENT", "patient_verified", patient_id=patient_id)
                self._upsert_edge(conn, g_nid, c_nid, "BELONGS_TO_CLASS", "patient_verified", patient_id=patient_id)

        labs = conn.execute(
            """SELECT canonical_code, test_name, value_numeric, unit, status, measured_date
               FROM lab_biomarkers WHERE patient_id = ? AND status IN ('high', 'low', 'critical')""",
            (patient_id,),
        ).fetchall()
        for lab in labs:
            l_nid = _nid("biomarker", lab["canonical_code"])
            self._upsert_node(conn, l_nid, "Biomarker", lab["canonical_code"], "curated")
            self._upsert_edge(
                conn,
                p_nid,
                l_nid,
                "HAS_ABNORMAL_LAB",
                "patient_verified",
                patient_id=patient_id,
                props={"value": lab["value_numeric"], "unit": lab["unit"], "status": lab["status"], "date": lab["measured_date"]},
            )

        conn.commit()

    def _hydrate_graph(self, conn: sqlite3.Connection, patient_id: str | None = None) -> nx.DiGraph:
        G = nx.DiGraph()
        nodes = conn.execute(
            "SELECT * FROM graph_nodes WHERE patient_id IS NULL OR patient_id = ?",
            (patient_id or "",),
        ).fetchall()
        for n in nodes:
            G.add_node(
                n["node_id"],
                node_type=n["node_type"],
                label=n["label"],
                trust_level=n["trust_level"],
                props=json.loads(n["props_json"] or "{}"),
            )
        edges = conn.execute(
            "SELECT * FROM graph_edges WHERE patient_id IS NULL OR patient_id = ?",
            (patient_id or "",),
        ).fetchall()
        for e in edges:
            G.add_edge(
                e["source_id"],
                e["target_id"],
                relation=e["relation"],
                trust_level=e["trust_level"],
                props=json.loads(e["props_json"] or "{}"),
            )
        return G

    def multi_hop_query(
        self,
        conn: sqlite3.Connection,
        seed_entities: list[str],
        patient_id: str | None = None,
        max_hops: int = 3,
    ) -> dict[str, Any]:
        G = self._hydrate_graph(conn, patient_id)
        start_nodes: set[str] = set()
        lower_seeds = [s.strip().lower() for s in seed_entities if s and len(s.strip()) >= 2]

        for nid, data in G.nodes(data=True):
            lbl = str(data.get("label", "")).lower()
            if any(s == lbl or (len(s) >= 4 and s in lbl) for s in lower_seeds):
                start_nodes.add(nid)

        if patient_id and f"patient:{patient_id}" in G and not start_nodes:
            start_nodes.add(f"patient:{patient_id}")

        paths: list[dict[str, Any]] = []
        evidence_items: list[dict[str, Any]] = []
        seen_paths: set[str] = set()

        for start in list(start_nodes)[:8]:
            # BFS up to max_hops
            queue: list[tuple[str, list[tuple[str, str, str, dict[str, Any]]]]] = [(start, [])]
            visited = {start}
            while queue:
                curr, trail = queue.pop(0)
                if len(trail) >= max_hops:
                    continue
                for nbr in G.successors(curr):
                    edata = G.edges[curr, nbr]
                    rel = edata.get("relation", "RELATED")
                    new_trail = trail + [(curr, rel, nbr, edata.get("props") or {})]
                    if rel in {"INTERACTS_WITH", "CONTRAINDICATED_WITH", "HAS_TIMING_RULE", "AVOID_FOOD", "BELONGS_TO_CLASS", "CONTAINS_INGREDIENT", "MAY_CAUSE"}:
                        parts = []
                        for s_id, r_name, t_id, _ in new_trail:
                            s_lbl = G.nodes[s_id].get("label", s_id)
                            t_lbl = G.nodes[t_id].get("label", t_id)
                            parts.append(f"{s_lbl} --[{r_name}]--> {t_lbl}")
                        summary = " | ".join(parts)
                        if summary not in seen_paths:
                            seen_paths.add(summary)
                            last_props = new_trail[-1][3]
                            cit = last_props.get("citation") or "Clinical Knowledge Graph"
                            extra = last_props.get("title") or last_props.get("rationale") or last_props.get("guidance") or ""
                            paths.append(
                                {
                                    "hops": len(new_trail),
                                    "summary": summary,
                                    "trust_level": edata.get("trust_level", "curated"),
                                    "citation": cit,
                                }
                            )
                            evidence_items.append(
                                {
                                    "id": f"kg-{uuid.uuid5(uuid.NAMESPACE_DNS, summary).hex[:10]}",
                                    "source_type": "knowledge_graph",
                                    "title": f"Graph {len(new_trail)}-Hop: {G.nodes[start].get('label', start)} → {G.nodes[nbr].get('label', nbr)}",
                                    "source_ref": cit,
                                    "content": f"{summary}. {extra}".strip(),
                                    "score": round(1.0 / (0.8 + 0.35 * len(new_trail)), 4),
                                    "pinned": False,
                                }
                            )
                    if nbr not in visited and len(new_trail) < max_hops:
                        visited.add(nbr)
                        queue.append((nbr, new_trail))

        paths.sort(key=lambda x: (-x["hops"], x["summary"]))
        return {"paths": paths[:18], "evidence": evidence_items[:12]}

    def export_subgraph(self, conn: sqlite3.Connection, patient_id: str) -> dict[str, Any]:
        G = self._hydrate_graph(conn, patient_id)
        p_nid = f"patient:{patient_id}"
        if p_nid not in G:
            return {"nodes": [], "edges": []}

        # Collect nodes within 3 hops of the patient
        sub_nodes: set[str] = {p_nid}
        frontier = {p_nid}
        for _ in range(3):
            nxt: set[str] = set()
            for u in frontier:
                for v in G.successors(u):
                    if len(sub_nodes) < 60:
                        nxt.add(v)
                        sub_nodes.add(v)
            frontier = nxt

        nodes_out = [
            {
                "id": nid,
                "label": G.nodes[nid].get("label", nid),
                "node_type": G.nodes[nid].get("node_type", "Entity"),
                "trust_level": G.nodes[nid].get("trust_level", "curated"),
            }
            for nid in sub_nodes
        ]
        edges_out = [
            {
                "source": u,
                "target": v,
                "relation": G.edges[u, v].get("relation", ""),
                "trust_level": G.edges[u, v].get("trust_level", "curated"),
            }
            for u, v in G.edges()
            if u in sub_nodes and v in sub_nodes
        ]
        return {"nodes": nodes_out, "edges": edges_out}
