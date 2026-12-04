"""Canonical Hierarchical Planning & Regulatory Catalog for Baja California Sur (BCS2050).

Single source of truth for Federal -> State -> Subregional/ANP -> Municipal planning
instruments across urban development, territorial/ecological zoning, energy, mobility,
water, protected areas, circular economy/waste, climate/risk, and municipal governance.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

CANONICAL_SECTORS: tuple[str, ...] = (
    "ordenamiento_territorial",
    "desarrollo_urbano",
    "energia",
    "movilidad_transporte",
    "agua",
    "medio_ambiente_anp",
    "economia_circular_residuos",
    "riesgos_clima",
    "desarrollo_administrativo",
)

TIER_LABELS_ES: dict[int, str] = {
    1: "Federal",
    2: "Estatal (BCS)",
    3: "Subregional / ANP / Acuífero",
    4: "Municipal",
}

TIER_LABELS_EN: dict[int, str] = {
    1: "Federal",
    2: "State (BCS)",
    3: "Subregional / Protected Area / Aquifer",
    4: "Municipal",
}

MUNICIPALITY_NAMES: dict[str, str] = {
    "03": "Baja California Sur (Estatal)",
    "03001": "Comondú",
    "03002": "Mulegé",
    "03003": "La Paz",
    "03008": "Los Cabos",
    "03009": "Loreto",
}

CORRIDOR_TO_MUN: dict[str, str] = {
    "CORR-VALLE-COMONDU": "03001",
    "CORR-MULEGE": "03002",
    "CORR-CENTRO-LA-PAZ": "03003",
    "CORR-SUR-CABOS": "03008",
    "CORR-NORTE-LORETO-MULEGE": "03009",
}

PRELACION_RULES_ES: list[str] = [
    "1. Jerarquía normativa obligatoria: Federal (LGAHOTDU, LGEEPA, LAN/LGA, ANP CONANP, Vedas 1954, PLADESE/PAMRNT) → Estatal (POERBCS 2026 y POETDU BCS, rectoría SEPUIMM) → Municipal (PMDU, PDUCP/PSDU/PPDU, POEL).",
    "2. El POERBCS 2026 (BOGE 21-ene-2026, 56 UGAs) fija el techo ecológico y los Criterios de Regulación Ecológica obligatorios sobre los PDU/PSDU y POEL municipales.",
    "3. En energía eléctrica del sistema aislado SIBCS/SIMUL, el PLADESE 2025–2039 (SENER) y PAMRNT 2025–2039 (CENACE) sustituyen y actualizan los escenarios previos del PRODESEN 2024–2038.",
    "4. Los Planes Municipales de Desarrollo (PMD 2024–2027) son instrumentos programáticos/administrativos de gestión y NO asignan usos de suelo ni sustituyen a un PMDU o PDU zonificador.",
    "5. Todo instrumento marcado como PROPUESTA_CONSULTA o APROBADO_SIN_BOGE carece aún de publicación definitiva en el Boletín Oficial del Gobierno del Estado (BOGE) para efectos vinculantes plenos.",
]

PRELACION_RULES_EN: list[str] = [
    "1. Binding legal hierarchy: Federal (LGAHOTDU, LGEEPA, Water Laws, CONANP Protected Areas, 1954 Water Bans, PLADESE/PAMRNT) → State (POERBCS 2026 & POETDU BCS) → Municipal (PMDU, PDUCP/PSDU/PPDU, POEL).",
    "2. POERBCS 2026 (Official Gazette 21-Jan-2026, 56 UGAs) sets the binding environmental ceiling above municipal urban plans (PDU/PSDU) and local ecological ordinances (POEL).",
    "3. For the isolated BCS power grids (SIBCS/SIMUL), SENER PLADESE 2025–2039 and CENACE PAMRNT 2025–2039 supersede earlier PRODESEN 2024–2038 baselines.",
    "4. Municipal Development Plans (PMD 2024–2027) are administrative agendas and do NOT establish legally binding land-use zoning (COS/CUS) in place of a PMDU/PDU.",
    "5. Any instrument tagged PROPUESTA_CONSULTA or APROBADO_SIN_BOGE is pending final Official Gazette (BOGE) publication.",
]


def _inst(
    *,
    instrument_id: str,
    name: str,
    instrument_type: str,
    hierarchy_tier: int,
    scope_cvegeo: str,
    sector: str,
    effective_year: int | None,
    status: str,
    summary: str,
    prelacion_note: str,
    source_uri: str,
    silver_registro_id: str | None = None,
    extra_silver_registro_ids: list[str] | None = None,
    gcs_pdf_uri: str | None = None,
) -> dict[str, Any]:
    return {
        "instrument_id": instrument_id,
        "name": name,
        "instrument_type": instrument_type,
        "hierarchy_tier": hierarchy_tier,
        "scope_cvegeo": scope_cvegeo,
        "sector": sector,
        "effective_year": effective_year,
        "status": status,
        "summary": summary,
        "prelacion_note": prelacion_note,
        "source_uri": source_uri,
        "silver_registro_id": silver_registro_id,
        "extra_silver_registro_ids": list(extra_silver_registro_ids or []),
        "gcs_pdf_uri": gcs_pdf_uri,
    }


PLANNING_INSTRUMENTS_CATALOG: list[dict[str, Any]] = [
    # =========================================================================
    # TIER 1: FEDERAL
    # =========================================================================
    _inst(
        instrument_id="INST-FED-LGAHOTDU-2016",
        name="Ley General de Asentamientos Humanos, Ordenamiento Territorial y Desarrollo Urbano (LGAHOTDU)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2016,
        status="VIGENTE",
        summary=(
            "Ley marco nacional que establece la concurrencia Federación-Estado-Municipios, la jerarquía de "
            "programas de ordenamiento territorial y desarrollo urbano, la congruencia obligatoria con el "
            "ordenamiento ecológico y el derecho a la ciudad."
        ),
        prelacion_note="Ley general federal rectora sobre la LDU de BCS y todos los PMDU/PDU/PSDU municipales.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=dd294df803cf4a31421f3533f6fd4be308305d6e6f43a89a07e6a30d72d0ddd5/11_T1_2016_Mexico_LGAHOTDU.pdf",
        silver_registro_id="mx_ordenamiento_documento-ley-general-de-asentamientos-humanos-ord_gob-mx_2016#dd294df803cf",
    ),
    _inst(
        instrument_id="INST-FED-PND-2025-2030",
        name="Plan Nacional de Desarrollo 2025–2030 (DOF 15/04/2025)",
        instrument_type="PLAN_NACIONAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Instrumento rector de la planeación nacional 2025–2030 publicado en el DOF: ejes de desarrollo "
            "sustentable, vivienda, agua, transición energética, infraestructura ferroviaria/carretera/portuaria "
            "y ordenamiento regional."
        ),
        prelacion_note="Cumbre de la planeación democrática federal; orienta los programas sectoriales y estatales de BCS.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/DOF_PND_2025_2030.md",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/DOF_PND_2025_2030.md",
    ),
    _inst(
        instrument_id="INST-FED-ENOT-2020-2040",
        name="Estrategia Nacional de Ordenamiento Territorial (ENOT 2020–2040, SEDATU)",
        instrument_type="ESTRATEGIA_NACIONAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2021,
        status="VIGENTE",
        summary=(
            "Estrategia territorial de largo plazo (20 años) derivada de la LGAHOTDU: sistemas urbano-rurales, "
            "capacidad de carga hídrica y ecológica en regiones áridas y costeras del noroeste."
        ),
        prelacion_note="Marco territorial federal vinculante de largo plazo para POETDU estatal y PMDU/PDU municipales.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/SEDATU_ENOT_2020_2040.pdf",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/SEDATU_ENOT_2020_2040.pdf",
    ),
    _inst(
        instrument_id="INST-FED-PNOTDU-2021-2024",
        name="Programa Nacional de Ordenamiento Territorial y Desarrollo Urbano (PNOTDU, SEDATU)",
        instrument_type="PROGRAMA_NACIONAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2021,
        status="VIGENTE",
        summary=(
            "Programa especial federal de SEDATU que operacionaliza la ENOT: contención de expansión urbana "
            "dispersa, consolidación intraurbana, equipamiento y resiliencia territorial."
        ),
        prelacion_note="Referencia metodológica federal de SEDATU para la elaboración y dictamen de PMDU/PDU.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/SEDATU_PNOTDU_2021_2024.pdf",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/SEDATU_PNOTDU_2021_2024.pdf",
    ),
    _inst(
        instrument_id="INST-FED-LGEEPA",
        name="Ley General del Equilibrio Ecológico y la Protección al Ambiente (LGEEPA)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="medio_ambiente_anp",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Marco federal de política ambiental, evaluación de impacto ambiental (MIA/DGIRA), áreas naturales "
            "protegidas federales y concurrencia de ordenamientos ecológicos regionales y locales."
        ),
        prelacion_note="Techo ambiental federal obligatorio para POERBCS, POEL municipales y proyectos costeros (03BS).",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/LGEEPA_Federal_Mexico.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/LGEEPA_Federal_Mexico.pdf",
    ),
    _inst(
        instrument_id="INST-FED-LGPGIR",
        name="Ley General para la Prevención y Gestión Integral de los Residuos (LGPGIR)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="economia_circular_residuos",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Regula la gestión integral de residuos sólidos urbanos, de manejo especial y peligrosos, "
            "responsabilidades municipales de limpia y sitios de disposición final conforme a NOM-083-SEMARNAT."
        ),
        prelacion_note="Marco federal de residuos articulado con la Ley General de Economía Circular y la Ley estatal 2026.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/LGPGIR_Federal_Mexico.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/LGPGIR_Federal_Mexico.pdf",
    ),
    _inst(
        instrument_id="INST-FED-LGEC-2026",
        name="Ley General de Economía Circular (DOF 19-01-2026)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="economia_circular_residuos",
        effective_year=2026,
        status="VIGENTE",
        summary=(
            "Marco federal obligatorio de responsabilidad extendida del productor (REP), parques de economía "
            "circular, simbiosis industrial, valorización de materiales y trazabilidad de residuos."
        ),
        prelacion_note="Ley general federal vigente (DOF 19-ene-2026) armonizada con la ley estatal de BCS (BOGE 05-feb-2026).",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_General_de_Economia_Circular_DOF_2026.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_General_de_Economia_Circular_DOF_2026.pdf",
    ),
    _inst(
        instrument_id="INST-FED-LAN",
        name="Ley de Aguas Nacionales (LAN)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Regula la explotación, uso o aprovechamiento de aguas nacionales, concesiones REPDA, zonas de veda, "
            "ZOFEMAT/cauces federales y la determinación de disponibilidad media anual (NOM-011-CONAGUA)."
        ),
        prelacion_note="Dominio federal exclusivo sobre acuíferos, concesiones y zonas federales hidráulicas.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_de_Aguas_Nacionales.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_de_Aguas_Nacionales.pdf",
    ),
    _inst(
        instrument_id="INST-FED-LGA",
        name="Ley General de Aguas (Federal)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Marco reglamentario federal del derecho humano al agua y saneamiento, gobernanza de cuenca y "
            "priorización del consumo humano y doméstico sobre otros usos en zonas de estrés hídrico."
        ),
        prelacion_note="Prevalece el derecho humano al agua y prioridad doméstica en acuíferos sobreexplotados de BCS.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_General_de_Aguas_Federal.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_General_de_Aguas_Federal.pdf",
    ),
    _inst(
        instrument_id="INST-FED-PNH-2026-2030",
        name="Programa Nacional Hídrico (PNH) 2026–2030 (CONAGUA, DOF 18-05-2026)",
        instrument_type="PROGRAMA_HIDRICO_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2026,
        status="VIGENTE",
        summary=(
            "Programa Sectorial CONAGUA 2026–2030 enfocado en tecnificación de distritos de riego (Santo Domingo "
            "0306 en Comondú), eficiencia física de OOMSAPAS, reúso terciario y control estricto de vedas."
        ),
        prelacion_note="Programa sectorial federal rector para inversiones hídricas, tecnificación agrícola y desalación.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/CONAGUA_Programa_Nacional_Hidrico_2026_2030_DOF_Sintesis.md",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/CONAGUA_Programa_Nacional_Hidrico_2026_2030_DOF_Sintesis.md",
    ),
    _inst(
        instrument_id="INST-FED-CONAGUA-DMA-2023",
        name="Acuerdo de Disponibilidad Media Anual de Aguas Subterráneas (653 Acuíferos, DOF 09-11-2023)",
        instrument_type="ACUERDO_DMA_CONAGUA",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2023,
        status="VIGENTE",
        summary=(
            "Determinación oficial CONAGUA de Disponibilidad Media Anual (DMA) para los acuíferos de México; "
            "en BCS documenta 39 acuíferos estatales (21 en déficit estricto + 0309 en cero) más 0228 interestatal."
        ),
        prelacion_note="Techo vinculante de extracción subterránea para nuevas concesiones y factibilidades urbanas.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2023-11-09_SEMARNAT_Acuerdo-DMA-653-acuiferos.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2023-11-09_SEMARNAT_Acuerdo-DMA-653-acuiferos.pdf",
    ),
    _inst(
        instrument_id="inst_veda_1954",
        name="Vedas Federales 1954 (Tipo III, Región Meridional de BCS)",
        instrument_type="REGULATORY_STATUTE",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="agua",
        effective_year=1954,
        status="VIGENTE",
        summary=(
            "Decretos de veda DOF 2 y 6 julio 1954 sobre extracciones subterráneas en la región meridional de "
            "Baja California Sur; operan como restricción jurídica concurrente con la DMA NOM-011-CONAGUA."
        ),
        prelacion_note="Restricción federal vigente sobre nuevas perforaciones y volúmenes en acuíferos del sur de BCS.",
        source_uri="BCSFP/02_water/",
    ),
    _inst(
        instrument_id="INST-FED-LPTE-2025",
        name="Ley de Planeación y Transición Energética (Federal)",
        instrument_type="LEY_FEDERAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Ley federal que rige la planeación vinculante del sector eléctrico y la transición energética, "
            "estableciendo el PLADESE como instrumento sustitutorio del PRODESEN y metas de energías limpias."
        ),
        prelacion_note="Marco legal superior de planeación eléctrica nacional aplicable al sistema aislado SIBCS/SIMUL.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_de_Planeacion_y_Transicion_Energetica.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/Ley_de_Planeacion_y_Transicion_Energetica.pdf",
    ),
    _inst(
        instrument_id="INST-FED-PLADESE-2025-2039",
        name="Plan de Desarrollo del Sector Eléctrico (PLADESE) 2025–2039 (SENER)",
        instrument_type="PROGRAMA_SECTORIAL_ENERGIA",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Programa vinculante SENER que sustituye al PRODESEN; para el sistema aislado BCS (SIBCS/SIMUL) "
            "proyecta CCI Los Cabos 240 MW, Termosolar BCS 350 MW, almacenamiento SAE/BESS 63 MW y estudios H2."
        ),
        prelacion_note="Programa sectorial vinculante vigente de generación eléctrica para BCS; sustituye PRODESEN.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025-10-17_SENER_PLADESE-2025-2039.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025-10-17_SENER_PLADESE-2025-2039.pdf",
    ),
    _inst(
        instrument_id="INST-FED-PAMRNT-2025-2039",
        name="Programa de Ampliación y Modernización de la Red Nacional de Transmisión (PAMRNT) 2025–2039 (CENACE)",
        instrument_type="PROGRAMA_RED_TRANSMISION",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Programa CENACE para transmisión y distribución (RNT/RGD): confirma postergación de interconexión "
            "HVDC SIBCS–SIN, operación aislada SIBCS/SIMUL (margen de reserva 35%), El Palmar B3 y 230 kV La Paz–Cabos."
        ),
        prelacion_note="Rige la capacidad de transmisión, interconexión de renovables y refuerzos de subestaciones en BCS.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025-12-19_CENACE_PAMRNT-RGD-MEM-2025-2039.pdf",
        silver_registro_id="03_energia_documento-2025-cenace-pamrnt-2025-2039-parte3-gobm_cenace_2025#61ec21d7e249",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025-12-19_CENACE_PAMRNT-RGD-MEM-2025-2039.pdf",
    ),
    _inst(
        instrument_id="inst_pamrnt",
        name="PAMRNT CENACE 2025–2039 (Registro Canónico Red Eléctrica)",
        instrument_type="REGULATORY_STATUTE",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Alias ontológico vinculado al PAMRNT 2025–2039 (CENACE) sobre cuellos de transmisión y "
            "distribución del SIBCS/SIMUL (ver INST-FED-PAMRNT-2025-2039)."
        ),
        prelacion_note="Equivalente al INST-FED-PAMRNT-2025-2039; preservado por integridad del grafo de conocimiento.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=61ec21d7e249259eea3445cd95ecb7e098426ad61da67751d1aff1ee2e91dbcc/2025_CENACE_PAMRNT-2025-2039-Parte3-gobmx.pdf",
    ),
    _inst(
        instrument_id="INST-FED-SEN-2025-2030",
        name="Plan de Fortalecimiento y Expansión del Sistema Eléctrico Nacional 2025–2030 (SENER / CFE)",
        instrument_type="PROGRAMA_SECTORIAL_ENERGIA",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Hoja de ruta operativa SENER/CFE 2025–2030 de proyectos prioritarios de generación firme, "
            "conversión, redes generales de distribución y confiabilidad eléctrica regional."
        ),
        prelacion_note="Alineado con PLADESE 2025–2039 y PAMRNT 2025–2039.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025_SENER-CFE_Plan-Fortalecimiento-SEN-2025-2030.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2025_SENER-CFE_Plan-Fortalecimiento-SEN-2025-2030.pdf",
    ),
    _inst(
        instrument_id="inst_prodesen",
        name="PRODESEN 2024–2038 (SENER, Referencia Histórica / Anexos SIBCS)",
        instrument_type="PROGRAMA_SECTORIAL_ENERGIA",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="energia",
        effective_year=2024,
        status="SUPERSEDIDO",
        summary=(
            "Programa indicativo previo de SENER (2024–2038) que documenta balances históricos de demanda, "
            "PIIRCE y proyectos del sistema aislado BCS; superado por PLADESE 2025–2039 bajo la LPTE."
        ),
        prelacion_note="Superado por PLADESE 2025–2039; útil como línea base de demanda y nodos históricos SIBCS.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2024-05-31_SENER_PRODESEN-2024-2038-Cap3-Demanda-consumo.pdf",
        silver_registro_id="03_energia_documento-2024-sener-prodesen-2024-2038-anexo2-pro_sener_2024#ef27f7fbfe2a",
        extra_silver_registro_ids=[
            "03_energia_documento-2024-sener-prodesen-2024-2038-cap4_sener_2024#0f23a484ceb9",
            "03_energia_documento-2024-sener-prodesen-2024-2038-anexo1-inf_sener_2024#e6f3330ceb8d",
            "03_energia_documento-2024-sener-prodesen-2024-2038-cap0_sener_2024#31b12aaca2ea",
        ],
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2024-05-31_SENER_PRODESEN-2024-2038-Cap3-Demanda-consumo.pdf",
    ),
    _inst(
        instrument_id="INST-FED-SICT-PSICT-2025-2030",
        name="Programa Sectorial de Infraestructura, Comunicaciones y Transportes (PSICT) 2025–2030 (SICT)",
        instrument_type="PROGRAMA_SECTORIAL_MOVILIDAD",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="movilidad_transporte",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Programa sectorial federal SICT 2025–2030 para carreteras federales (Mex-1 Transpeninsular, Mex-19), "
            "conectividad portuaria/aeroportuaria, seguridad vial y logística regional."
        ),
        prelacion_note="Instrumento federal rector de infraestructura carretera, portuaria y de transporte en BCS.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=54740480da46de7120a85b8a7de25f02cf38cd749af4ecb7ac82e49f2bcc3e12/2025-09-05_SICT_Programa-Sectorial-Infraestructura-Comunicaciones-Transportes-2025-2030.pdf",
        silver_registro_id="03_movilidad_documento-1programa-sectorial-de-infraestructura-c_sict_20250905#54740480da46",
    ),
    _inst(
        instrument_id="INST-FED-SICT-TRANSPENINSULAR-2022",
        name="Convenio SICT–BCS Ampliación Carretera Transpeninsular (Tramo Guerrero Negro–Vizcaíno)",
        instrument_type="CONVENIO_INFRAESTRUCTURA",
        hierarchy_tier=1,
        scope_cvegeo="03002",
        sector="movilidad_transporte",
        effective_year=2022,
        status="VIGENTE",
        summary=(
            "Convenio de coordinación y reasignación de recursos SICT–Gobierno de BCS para ampliación de la "
            "Carretera Transpeninsular Mex-1 en el corredor norte Guerrero Negro–Vizcaíno (Mulegé)."
        ),
        prelacion_note="Instrumento de inversión federal-estatal en corredor troncal norte Mex-1.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=98ff69c837622b3f390651878a6d52b10baf65796dd124a9a9f009906b8cd939/2022-08-03_SICT_Convenio-ampliacion-Transpeninsular-Guerrero-Negro-Vizcaino.pdf",
        silver_registro_id="03_movilidad_documento-convenio-de-coordinacion-en-materia-de-r_sict_20220803#98ff69c83762",
    ),
    # =========================================================================
    # TIER 2: ESTATAL (BCS)
    # =========================================================================
    _inst(
        instrument_id="inst_poerbcs",
        name="Programa de Ordenamiento Ecológico Regional de BCS (POERBCS 2026, BOGE No. 09)",
        instrument_type="ORDENAMIENTO_ECOLOGICO_REGIONAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2026,
        status="VIGENTE",
        summary=(
            "Decreto estatal publicado en BOGE Extraordinario No. 09 (21-ene-2026) con 56 Unidades de Gestión "
            "Ambiental (UGAs MOE56), políticas ambientales (Aprovechamiento, Protección, Restauración, "
            "Preservación), fichas por UGA y Criterios de Regulación Ecológica (CRE). Rectoría de SEPUIMM."
        ),
        prelacion_note="Techo ecológico estatal obligatorio sobre todos los PDU, PSDU, PPDU y POEL municipales.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=dcc9df46890702f5664d789dfaf8c64e4e8c9927995dc618c9088af724ae5116/2026-01-21_BOGE-BCS_POERBCS-Decreto-Boletin-Oficial-No09.pdf",
        silver_registro_id="03_normativa_documento-2026-01-21-boge-bcs-poerbcs-decreto-bole_gob-bcs_20260121#dcc9df468907",
        extra_silver_registro_ids=[
            "03_ordenamiento_documento-2025-sepuimm-poerbcs-uga-fichas_gob-bcs_2025#4908e99ee2a9",
            "03_ordenamiento_documento-criterios-de-regulacion-ecologica-moebcs_gob-bcs_2025#bc89e1bd7da2",
        ],
    ),
    _inst(
        instrument_id="INST-EST-POETDU-BCS-2024",
        name="Programa Estatal de Ordenamiento Territorial y Desarrollo Urbano de BCS (POETDU)",
        instrument_type="ORDENAMIENTO_TERRITORIAL_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="ordenamiento_territorial",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Instrumento estatal bajo rectoría de SEPUIMM que articula el sistema estatal de ciudades, "
            "corredores territoriales, reservas de crecimiento y congruencia entre LGAHOTDU y los PMDU/PDU."
        ),
        prelacion_note="Marco estatal de ordenamiento territorial y desarrollo urbano por encima de los PMDU/PDU.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=19cd7f11fee361f03f22c5830dadce0aa72f5ca8162d8c3b3fb569bc28062c2c/11_T1_2024_BCS_POETDU.pdf",
        silver_registro_id="03_ordenamiento_documento-250929-tomo-2-imp_gob-bcs_2024#19cd7f11fee3",
    ),
    _inst(
        instrument_id="inst_ped",
        name="Plan Estatal de Desarrollo de Baja California Sur (PED) 2021–2027",
        instrument_type="PLAN_ESTATAL_DESARROLLO",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="desarrollo_administrativo",
        effective_year=2022,
        status="VIGENTE",
        summary=(
            "Agenda sexenal del Gobierno de BCS (publicación mar-2022): define ejes estratégicos de agua, "
            "turismo, infraestructura, vivienda y energía; alinea dependencias estatales (SEPUIMM/SETUE/CEA)."
        ),
        prelacion_note="Instrumento rector programático estatal; no sustituye los criterios vinculantes del POERBCS.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=83184258c30fd3d9a46ae41f53ae1044854a3972e12991cf93f57f978d8efef9/2022-03-23_Gobierno-BCS_Plan-Estatal-de-Desarrollo-2021-2027.pdf",
        silver_registro_id="03_ordenamiento_documento-2022-03-23-gobierno-bcs-plan-estatal-de_gob-bcs_20220323#83184258c30f",
    ),
    _inst(
        instrument_id="INST-EST-LDU-BCS",
        name="Ley de Desarrollo Urbano del Estado de Baja California Sur (Texto Vigente Consolidado)",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="desarrollo_urbano",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Texto vigente consolidado (Congreso de BCS): regula la planeación urbana estatal y municipal en BCS, "
            "facultades de dictamen de congruencia de SEPUIMM, zonificación primaria/secundaria, fraccionamientos "
            "y publicación obligatoria en BOGE."
        ),
        prelacion_note="Base legal estatal vigente para la validez, consulta pública y publicación de PMDU, PDU, PSDU y PPDU.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Desarrollo_Urbano_BCS_Vigente.md",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Desarrollo_Urbano_BCS_Vigente.md",
    ),
    _inst(
        instrument_id="INST-EST-LEY-MOVILIDAD-BCS-2023",
        name="Ley de Movilidad y Seguridad Vial del Estado de Baja California Sur",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="movilidad_transporte",
        effective_year=2023,
        status="VIGENTE",
        summary=(
            "Ley estatal armonizada con la LGMSV (Decreto 2942, Congreso de BCS): establece la pirámide/jerarquía "
            "de la movilidad, seguridad vial, calles completas, transporte no motorizado y competencias municipales/estatales."
        ),
        prelacion_note="Ley marco estatal de movilidad; vinculante para manuales de calles, PIMUS, PDU y proyectos viales en BCS.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Movilidad_Seguridad_Vial_BCS.md",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Movilidad_Seguridad_Vial_BCS.md",
    ),
    _inst(
        instrument_id="INST-EST-LEY-TRANSPORTE-BCS",
        name="Ley de Transporte para el Estado de Baja California Sur",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="movilidad_transporte",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Texto vigente consolidado (Congreso de BCS): regula concesiones, permisos, rutas, modalidades "
            "de transporte público colectivo, individual, de carga y turístico en el territorio estatal."
        ),
        prelacion_note="Marco regulatorio operativo estatal del servicio público de transporte y coordinación intermunicipal.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Transporte_BCS.md",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CBCS_Ley_Transporte_BCS.md",
    ),
    _inst(
        instrument_id="INST-EST-LEEPA-BCS",
        name="Ley de Equilibrio Ecológico y Protección del Ambiente del Estado de BCS (LEEPA)",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="medio_ambiente_anp",
        effective_year=2018,
        status="VIGENTE",
        summary=(
            "Ley ambiental estatal que regula el ordenamiento ecológico estatal (POERBCS) y municipal (POEL), "
            "evaluación ambiental de competencia estatal y áreas naturales protegidas estatales."
        ),
        prelacion_note="Sustento jurídico estatal del POERBCS y de los POEL municipales.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=e10d588a5ec4b0e355ed0e2fc0e0d6b49e8504df266ccadde968039b499da218/2018-12-12_Contraloria-BCS_Ley-Equilibrio-Ecologico-y-Proteccion-del-Ambiente.pdf",
        silver_registro_id="03_normativa_documento-decreto-no-829_gob-bcs_20181212#e10d588a5ec4",
    ),
    _inst(
        instrument_id="inst_ley_aguas",
        name="Ley de Aguas del Estado de Baja California Sur (Reforma 10-09-2025)",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Regula la Comisión Estatal del Agua (CEA BCS) y los organismos operadores municipales (OOMSAPAS), "
            "factibilidades hidráulicas, tarifas, saneamiento y reúso de aguas tratadas."
        ),
        prelacion_note="Rige a CEA BCS y OOMSAPAS municipales bajo las concesiones y vedas federales de CONAGUA.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=66c9619cceee9daab0e7be1b64dccfa380f90ad837538ee0a3f00ee707901d67/2025-09-10_Congreso-BCS_Ley-de-Aguas-del-Estado.pdf",
        silver_registro_id="03_normativa_documento-decreto-1321_congreso-bcs_20250910#66c9619cceee",
    ),
    _inst(
        instrument_id="INST-BCS-RESIDUOS-EC-2026",
        name="Ley de Prevención, Gestión Integral de Residuos y Economía Circular de BCS (BOGE 05-02-2026)",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="economia_circular_residuos",
        effective_year=2026,
        status="VIGENTE",
        summary=(
            "Ley estatal promulgada el 05-feb-2026: exige separación obligatoria en fuente, estaciones de "
            "transferencia/MRF, valorización de residuos orgánicos y de construcción (RCD) y cierre gradual de tiraderos."
        ),
        prelacion_note="Obligatoria para los cinco municipios y grandes generadores turísticos en BCS.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/BCS_Nueva_Ley_Residuos_y_Economia_Circular_2026_Resumen.md",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/BCS_Nueva_Ley_Residuos_y_Economia_Circular_2026_Resumen.md",
    ),
    _inst(
        instrument_id="INST-EST-LEY-CATASTRO-BCS",
        name="Ley de Catastro para los Municipios del Estado de BCS",
        instrument_type="LEY_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="desarrollo_urbano",
        effective_year=2021,
        status="VIGENTE",
        summary=(
            "Establece normas técnicas catastrales, valuación inmobiliaria, integración cartográfica municipal y "
            "coordinación fiscal entre ayuntamientos y gobierno estatal."
        ),
        prelacion_note="Marco catastral aplicable a predios urbanos y rústicos de los cinco municipios.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=0604f68467133d8a4fc17f141b7199f8b967d80751faa0cf76c7a0a5da3d274c/BCS_Ley_Catastro_Municipios.pdf",
        silver_registro_id="03_poblacion_documento-microsoft-word-lcatastrobcs-2_implan-lc_2021#0604f6846713",
    ),
    _inst(
        instrument_id="INST-EST-PHE-CEABCS",
        name="Programa Hídrico Estatal (PHE) — Comisión Estatal del Agua BCS",
        instrument_type="PROGRAMA_HIDRICO_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="agua",
        effective_year=2018,
        status="VIGENTE",
        summary=(
            "Diagnóstico y cartera de planeación hídrica estatal (CEA BCS) por municipio y acuífero, cobertura "
            "de agua potable, saneamiento y fuentes alternas de abastecimiento."
        ),
        prelacion_note="Referencia sectorial estatal subordinada a la disponibilidad oficial DOF CONAGUA y PNH.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=e02315d5c70184744605a3605fe95566d2d9e9c1e7d17b69cd174f59319f8a3e/11_T1_2018_CEABCS_PHE.pdf",
        silver_registro_id="03_ordenamiento_documento-11-t1-2018-ceabcs-phe_gob-bcs_2018#e02315d5c701",
    ),
    _inst(
        instrument_id="INST-EST-PEACC-BCS",
        name="Plan Estatal de Acción ante el Cambio Climático de Baja California Sur (PEACC)",
        instrument_type="PROGRAMA_CLIMA_ESTATAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="riesgos_clima",
        effective_year=2012,
        status="VIGENTE",
        summary=(
            "Estrategia estatal de mitigación y adaptación climática: vulnerabilidad costera, ciclones, estrés "
            "hídrico, manglares y transición energética en BCS."
        ),
        prelacion_note="Referencia estatal de adaptación climática complementada por el POERBCS 2026.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=8a1fa4e3c9a992f9c729ed26afe98437606f440b9f8a3afa5c21d684c28909d9/11_T1_2012_BCS_PEACC.pdf",
        silver_registro_id="03_ordenamiento_documento-11-t1-2012-bcs-peacc_gob-bcs_2012#8a1fa4e3c9a9",
    ),
    # =========================================================================
    # TIER 3: SUBREGIONAL / ANP FEDERALES / ACUÍFEROS
    # =========================================================================
    _inst(
        instrument_id="INST-ANP-VIZCAINO-2000",
        name="Programa de Manejo Reserva de la Biosfera El Vizcaíno (CONANP)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=3,
        scope_cvegeo="03002",
        sector="medio_ambiente_anp",
        effective_year=2000,
        status="VIGENTE",
        summary=(
            "Zonificación núcleo/amortiguamiento y reglas administrativas de la mayor ANP de México (~2.5 M ha) "
            "en Mulegé (incluye Guerrero Negro, Laguna Ojo de Liebre y San Ignacio)."
        ),
        prelacion_note="Decreto y Programa de Manejo federal CONANP obligatorio sobre planes municipales en Mulegé.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=8b8d7efa9a08be20991d386c1ab7f4583b2c0e04015bf659b939a5fd384902f3/2000-09-01_CONANP_Programa_manejo_RB_El_Vizcaino.pdf",
        silver_registro_id="03_conservacion_documento-2000-09-01-conanp-programa-manejo-rb-el_conanp_2000#8b8d7efa9a08",
    ),
    _inst(
        instrument_id="INST-ANP-SIERRA-LAGUNA-2003",
        name="Programa de Manejo Reserva de la Biosfera Sierra La Laguna (CONANP)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=3,
        scope_cvegeo="03",
        sector="medio_ambiente_anp",
        effective_year=2003,
        status="VIGENTE",
        summary=(
            "Reglas de manejo y zonas núcleo/amortiguamiento de la principal fábrica de recarga hídrica del sur "
            "de BCS (entre La Paz y Los Cabos)."
        ),
        prelacion_note="Restricción federal CONANP vinculante para La Paz y Los Cabos; prohíbe urbanización en zona núcleo.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=21628678546b8691075400ade640a119560533d1e9a3998eaa5e02ce242c0212/2003-06-19_CONANP_Programa_manejo_RB_Sierra_La_Laguna.pdf",
        silver_registro_id="03_conservacion_documento-sierrap1-sin-n-ok_conanp_2003#21628678546b",
    ),
    _inst(
        instrument_id="INST-ANP-BAHIA-LORETO-2019",
        name="Programa de Manejo Parque Nacional Bahía de Loreto (SEMARNAT / CONANP)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=3,
        scope_cvegeo="03009",
        sector="medio_ambiente_anp",
        effective_year=2019,
        status="VIGENTE",
        summary=(
            "Reglas de aprovechamiento marino-costero, fondeo, turismo náutico y subzonificación de conservación "
            "frente a la costa de Loreto."
        ),
        prelacion_note="Veto/regulación federal CONANP en polígono marino-insular frente a Loreto y Puerto Escondido.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=b1ba2830fc9e9119ee0b7d479fda263f706e8199df9d2995b9b904f47a667fb3/2019-04-23_SEMARNAT_DOF_resumen_PM_PN_Bahia_de_Loreto.pdf",
        silver_registro_id="03_mar-costa_documento-2019-04-23-semarnat-dof-resumen-pm-pn-ba_semarnat_2020#b1ba2830fc9e",
    ),
    _inst(
        instrument_id="INST-ANP-CABO-PULMO-2009",
        name="Programa de Manejo Parque Nacional Cabo Pulmo (CONANP)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=3,
        scope_cvegeo="03008",
        sector="medio_ambiente_anp",
        effective_year=2009,
        status="VIGENTE",
        summary=(
            "Subzonificación arrecifal y reglas de capacidad de carga turística para el sistema coralino de Cabo "
            "Pulmo en el municipio de Los Cabos."
        ),
        prelacion_note="Regulación federal estricta CONANP; condiciona desarrollos colindantes en Cabo del Este.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=1367c2235ca9795b445c1f5f780f300436ffc34cf1d13bfd2b3c734a142847d2/2009-11-13_CONANP_Programa_manejo_PN_Cabo_Pulmo.pdf",
        silver_registro_id="03_poblacion_documento-2009-11-13-conanp-programa-manejo-pn-cab_conanp_2007#1367c2235ca9",
    ),
    _inst(
        instrument_id="INST-ANP-BALANDRA-2015",
        name="Programa de Manejo Área de Protección de Flora y Fauna Balandra (CONANP)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=3,
        scope_cvegeo="03003",
        sector="medio_ambiente_anp",
        effective_year=2015,
        status="VIGENTE",
        summary=(
            "Subzonificación ecológica, protección de manglar/dunas costeras, capacidad de carga y reglas "
            "administrativas del APFF Balandra en el municipio de La Paz (CONANP SIMEC 131)."
        ),
        prelacion_note="Regulación federal estricta CONANP; prohíbe cambios de uso de suelo incompatibles y delimita área de influencia costera de La Paz.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CONANP_PM_APFF_Balandra.pdf",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/CONANP_PM_APFF_Balandra.pdf",
    ),
    _inst(
        instrument_id="INST-ACUIFERO-DMA-LAPAZ-0324",
        name="Actualización de Disponibilidad Media Anual Acuífero La Paz (0324) — CONAGUA",
        instrument_type="NORMATIVA_TECNICA",
        hierarchy_tier=3,
        scope_cvegeo="03003",
        sector="agua",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Memoria técnica oficial CONAGUA del balance hidrogeológico, recarga, descarga comprometida y "
            "volumen concesionado del acuífero 0324 La Paz (en déficit hídrico y veda)."
        ),
        prelacion_note="Soporte técnico oficial de CONAGUA bajo Acuerdo DMA 2023 y veda 1954.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=c799d17c53a9775b7c5e61e391ea2fa9107951c521a7dd10b58341a78ae1fa85/2024-01-01_CONAGUA_Actualizacion-DMA-Acuifero-La-Paz-0324.pdf",
        silver_registro_id="03_agua_documento-2024-01-01-conagua-actualizacion-dma-acu-c799d17c_conagua_2024#c799d17c53a9",
    ),
    _inst(
        instrument_id="INST-ACUIFERO-DMA-SJC-0319",
        name="Actualización de Disponibilidad Media Anual Acuífero San José del Cabo (0319) — CONAGUA",
        instrument_type="NORMATIVA_TECNICA",
        hierarchy_tier=3,
        scope_cvegeo="03008",
        sector="agua",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Balance hidrogeológico oficial CONAGUA del acuífero 0319 San José del Cabo (principal fuente "
            "subterránea del corredor turístico de Los Cabos)."
        ),
        prelacion_note="Soporte técnico oficial de CONAGUA para factibilidades hídricas en Los Cabos.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=3e97c4d9b300957f529aa599c1a4d9f640329e1c023c9c7e451ab5cab8657f51/2024-01-01_CONAGUA_Actualizacion-DMA-Acuifero-San-Jose-del-Cabo-0319.pdf",
        silver_registro_id="03_agua_documento-2024-01-01-conagua-actualizacion-dma-acu-3e97c4d9_conagua_2024#3e97c4d9b300",
    ),
    _inst(
        instrument_id="INST-ACUIFERO-DMA-CSL-0317",
        name="Actualización de Disponibilidad Media Anual Acuífero Cabo San Lucas (0317) — CONAGUA",
        instrument_type="NORMATIVA_TECNICA",
        hierarchy_tier=3,
        scope_cvegeo="03008",
        sector="agua",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Balance hidrogeológico oficial CONAGUA del acuífero 0317 Cabo San Lucas (en déficit crítico, "
            "dependiente de acueductos y plantas desaladoras)."
        ),
        prelacion_note="Soporte técnico oficial CONAGUA para restricción de nuevas extracciones en Cabo San Lucas.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=544f713082770d8c037b6abf1499baf9653aae05e14056d8c28b681689f1652a/2024-01-01_CONAGUA_Actualizacion-DMA-Acuifero-Cabo-San-Lucas-0317.pdf",
        silver_registro_id="03_agua_documento-2024-01-01-conagua-actualizacion-dma-acu-544f7130_conagua_2024#544f71308277",
    ),
    # =========================================================================
    # TIER 4: MUNICIPAL — COMONDÚ (03001)
    # =========================================================================
    _inst(
        instrument_id="INST-MUN-03001-PMDU-2025",
        name="Programa Municipal de Desarrollo Urbano (PMDU) de Comondú (Julio 2025, coord. SEDATU)",
        instrument_type="PMDU",
        hierarchy_tier=4,
        scope_cvegeo="03001",
        sector="desarrollo_urbano",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Instrumento municipal integral de desarrollo urbano de Comondú (250 pp., elaborado con coordinación "
            "institucional de SEDATU): diagnóstico físico-espacial, sistema de localidades (Cd. Constitución, "
            "Cd. Insurgentes, Pto. San Carlos, Pto. Adolfo López Mateos), riesgos, movilidad y cartera estratégica."
        ),
        prelacion_note=(
            "Subordinado al POERBCS 2026 y POETDU BCS; no sustituye a los PDU de centro de población con "
            "zonificación predial detallada (actualmente ausentes)."
        ),
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=37666bd9108c04d2d99edecba3ad8f561ee16cee4135a88f88b0d2f48fc0c8a2/2025-12_Ayuntamiento-Comondu_PMDU-Vision-2025.pdf",
        silver_registro_id="03-001_ordenamiento_documento-2025-12-ayuntamiento-comondu-pmdu-vision_ayto-comondu_202512#37666bd9108c",
    ),
    _inst(
        instrument_id="INST-MUN-03001-PMD-2024-2027",
        name="Plan Municipal de Desarrollo de Comondú 2024–2027",
        instrument_type="PMD",
        hierarchy_tier=4,
        scope_cvegeo="03001",
        sector="desarrollo_administrativo",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Plan rector de gestión administrativa municipal de Comondú 2024–2027: prioridades de servicios "
            "públicos, agua potable, desarrollo agropecuario-pesquero e infraestructura."
        ),
        prelacion_note="Instrumento programático administrativo; no regula usos de suelo ni sustituye al PMDU.",
        source_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-Comondu_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
        gcs_pdf_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-Comondu_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
    ),
    # =========================================================================
    # TIER 4: MUNICIPAL — MULEGÉ (03002)
    # =========================================================================
    _inst(
        instrument_id="INST-MUN-03002-PMD-2024-2027",
        name="Plan Municipal de Desarrollo de Mulegé 2024–2027",
        instrument_type="PMD",
        hierarchy_tier=4,
        scope_cvegeo="03002",
        sector="desarrollo_administrativo",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Plan de gobierno municipal de Mulegé 2024–2027 (165 pp.): ejes de servicios básicos en Santa "
            "Rosalía, Guerrero Negro, Vizcaíno y Heroica Mulegé, agua e infraestructura."
        ),
        prelacion_note="Instrumento administrativo; no asigna zonificación urbana (Mulegé carece aún de PMDU aprobado).",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=f167f9bca44dfa3b23f798d3f1d98ce73b653d1b710ceaf4ae533578aa48ce62/2025-06-01_Ayuntamiento-Mulege_Plan-Municipal-Desarrollo-2024-2027.pdf",
        silver_registro_id="03-002_ordenamiento_documento-2025-06-01-ayuntamiento-mulege-plan-muni_ayto-mulege_20250601#f167f9bca44d",
    ),
    # =========================================================================
    # TIER 4: MUNICIPAL — LA PAZ (03003)
    # =========================================================================
    _inst(
        instrument_id="inst_pdu_lapaz",
        name="PDUCP Centro de Población de La Paz (2018)",
        instrument_type="PDU_CENTRO_POBLACION",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=2018,
        status="VIGENTE",
        summary=(
            "Programa de Desarrollo Urbano del Centro de Población de La Paz (379 pp. + capa GIS Visor Urbano): "
            "zonificación secundaria COS/CUS/CAS, estructura vial, reservas de crecimiento e infill en la capital."
        ),
        prelacion_note="Vigente para zonificación de La Paz sujeto al techo del POERBCS 2026 (UGA BCS41AS) y DMA 0324.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=84292e6a73fcaf62c098d452297d6fd9610462cf1318118fc288df6f3942e49c/LaPaz_PDUCP_2018.pdf",
        silver_registro_id="03_poblacion_documento-lapaz-pducp-2018_implan-lc_2018#84292e6a73fc",
    ),
    _inst(
        instrument_id="INST-MUN-03003-APSRDU-BARRILES-2024",
        name="Actualización PSRDU Los Barriles–El Cardonal 2024 (IMPLAN La Paz)",
        instrument_type="PSDU",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Actualización subregional (467 pp. + capa GIS) del corredor Los Barriles–El Cardonal en La Paz: "
            "usos turísticos/habitacionales, arroyos, movilidad costera y equipamiento."
        ),
        prelacion_note="Opera bajo UGA BCS31AS del POERBCS 2026; complementa el PSDU 2012–2013.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=81c18c0b31b57dd2f0a772e2add8960e2e977b6942b70162de8d3ea24ec42fc7/2024_IMPLAN-La-Paz_APSRDU-Los-Barriles-El-Cardonal.pdf",
        silver_registro_id="03-003_ordenamiento_documento-2024-implan-la-paz-apsrdu-los-barriles-e_implan-lp_2024#81c18c0b31b5",
    ),
    _inst(
        instrument_id="INST-MUN-03003-APSRDU-TODOS-SANTOS-2024",
        name="Actualización PSRDU Todos Santos–El Pescadero–Las Playitas 2024 (IMPLAN La Paz)",
        instrument_type="PSDU",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Actualización subregional (518 pp. + capa GIS) del corredor Pacífico Todos Santos–El Pescadero: "
            "densidades de baja intensidad, conservación agrícola-oasis y lineamientos costeros."
        ),
        prelacion_note="Articulado con UGA BCS32AS del POERBCS 2026 y disponibilidad de los acuíferos 0313/0314.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=fbe7cfcc7c02724722733d14840ff996b079620dd1a050957596f1f8ea99fc95/2024_IMPLAN-La-Paz_APSRDU-Todos-Santos-El-Pescadero-Las-Playitas_web.pdf",
        silver_registro_id="03_mar-costa_documento-2024-implan-la-paz-apsrdu-todos-santos-e_implan-lc_2024#fbe7cfcc7c02",
    ),
    _inst(
        instrument_id="INST-MUN-03003-PPDU-PLANES-SARGENTO-2024",
        name="PPDU Los Planes–Ensenada de Muertos–El Sargento 2024 (IMPLAN La Paz)",
        instrument_type="PPDU",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Programa Parcial de Desarrollo Urbano (496 pp. + capa GIS) para La Ventana–El Sargento–Los Planes: "
            "zonificación de usos, restricciones por arroyos e infraestructura."
        ),
        prelacion_note="Sujeto al POERBCS 2026 y al balance del acuífero 0323 Los Planes.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=06fa5c965d6f9b5923f8d3f109ccc6ac603e1efe2a2bcba273eb1ac071950fbf/2024_IMPLAN-La-Paz_PPDU-Los-Planes-Ensenada-Muertos-El-Sargento_web.pdf",
        silver_registro_id="03-003_ordenamiento_documento-2024-implan-la-paz-ppdu-los-planes-ensen_implan-lp_2024#06fa5c965d6f",
    ),
    _inst(
        instrument_id="INST-MUN-03003-PMDU-ACTA-2025",
        name="Acta de Cabildo de Aprobación del PMDU La Paz 2024–2027",
        instrument_type="PMDU",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=2025,
        status="APROBADO_SIN_BOGE",
        summary=(
            "Acta oficial de sesión de Cabildo de La Paz que aprueba el nuevo PMDU municipal (356 pp.); "
            "pendiente de dictamen de congruencia y publicación íntegra en el BOGE."
        ),
        prelacion_note="No surte efectos plenos frente a terceros hasta su publicación en BOGE conforme a la LDU BCS.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=9ed7579c53a5b590028e0d1c598ea8105eae56ea758b37c38c087ce1d852fff2/2025_Ayuntamiento-La-Paz_Acta-Cabildo-aprobacion-PMDU.pdf",
        silver_registro_id="03-003_ordenamiento_documento-2025-ayuntamiento-la-paz-acta-cabildo-ap_ayto-la-paz_2025#9ed7579c53a5",
    ),
    _inst(
        instrument_id="INST-MUN-03003-PMD-2024-2027",
        name="Plan Municipal de Desarrollo de La Paz 2024–2027",
        instrument_type="PMD",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_administrativo",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Plan de administración municipal de La Paz 2024–2027 sobre servicios urbanos, movilidad, "
            "agua (OOMSAPAS La Paz) y gestión territorial."
        ),
        prelacion_note="Plan programático de administración; no sustituye al PDUCP 2018 ni al PMDU en trámite.",
        source_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-La-Paz_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
        gcs_pdf_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-La-Paz_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
    ),
    # =========================================================================
    # TIER 4: MUNICIPAL — LOS CABOS (03008)
    # =========================================================================
    _inst(
        instrument_id="inst_pdu_cabos",
        name="PDU 2040 San José del Cabo–Cabo San Lucas (2ª Actualización, BOGE 06-05-2013)",
        instrument_type="PDU_CENTRO_POBLACION",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="desarrollo_urbano",
        effective_year=2013,
        status="VIGENTE",
        summary=(
            "Instrumento urbano vigente de Los Cabos (313 pp. + Tabla de Compatibilidad de Usos + capas GIS "
            "IMPLAN v3): zonificación secundaria, estructura vial, corredores de transporte y equipamiento."
        ),
        prelacion_note="Vigente bajo UGA BCS40AS del POERBCS 2026; 3ª actualización (consulta 2023) aún sin BOGE.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=e957806fec0569b2240165ac4c0ffc3cb781b338866b85125158b9e524d5549a/2013-05-06_IMPLAN-Los-Cabos_PDU-2040-Segunda-Actualizacion.pdf",
        silver_registro_id="03_ordenamiento_documento-2013-05-06-implan-los-cabos-pdu-2040-seg_implan-lc_2013#e957806fec05",
        extra_silver_registro_ids=[
            "03_poblacion_documento-2013-implan-los-cabos-pdu-2040-tabla-de_implan-lc_2013#9d0b1e836b33",
        ],
    ),
    _inst(
        instrument_id="inst_poel_cabos",
        name="POEL Participativo de Los Cabos — Propuesta de Modelo V4 (Nov 2025)",
        instrument_type="POEL",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="ordenamiento_territorial",
        effective_year=2025,
        status="PROPUESTA_CONSULTA",
        summary=(
            "Propuesta técnica V4 (237 pp.) de actualización del Programa de Ordenamiento Ecológico Local "
            "de Los Cabos (incluye UGAs en La Ribera y Cabo del Este) sometida a consulta pública en 2026."
        ),
        prelacion_note="En consulta/propuesta; hasta su decreto, operan POERBCS 2026 y POEL 1995 en lo conducente.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=1ff3ff6970578f453b6e2ee862fb6dd93a1724b7349bb5fead73a7c0304fcba4/2025-11-18_Ayuntamiento-Los-Cabos_POEL-Propuesta-de-Modelo-V4.pdf",
        silver_registro_id="03-008_ordenamiento_documento-programa-de-ordenamiento-ecologico-local_ayto-los-cabos_20251118#1ff3ff697057",
    ),
    _inst(
        instrument_id="INST-MUN-03008-OOMSAPAS-NORMAS",
        name="Normas y Lineamientos Técnicos de Agua y Drenaje (OOMSAPAS Los Cabos)",
        instrument_type="NORMATIVA_TECNICA",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="agua",
        effective_year=2012,
        status="VIGENTE",
        summary=(
            "Lineamientos técnicos obligatorios de OOMSAPASLC para dotaciones, redes hidráulicas, "
            "alcantarillado, plantas de tratamiento, reúso en red morada y factibilidades en Los Cabos."
        ),
        prelacion_note="Normativa técnica municipal de infraestructura hidráulica bajo la Ley de Aguas de BCS.",
        source_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2012-01-01_OOMSAPAS-Los-Cabos_Normas-y-Lineamientos-Tecnicos-Agua-Drenaje.pdf",
        gcs_pdf_uri="gs://bcs2050-gis-foster/04_partner_delivery/foster_partners/foster_rfi_20261123/03_regulatory_and_programs/2012-01-01_OOMSAPAS-Los-Cabos_Normas-y-Lineamientos-Tecnicos-Agua-Drenaje.pdf",
    ),
    _inst(
        instrument_id="INST-MUN-03008-PMD-2024-2027",
        name="Plan Municipal de Desarrollo de Los Cabos 2024–2027",
        instrument_type="PMD",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="desarrollo_administrativo",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Plan de gobierno municipal de Los Cabos 2024–2027: estrategia de agua potable/desalación, "
            "movilidad, vivienda, ordenamiento y obra pública."
        ),
        prelacion_note="Plan programático de administración; no modifica usos de suelo del PDU 2040 ni el POERBCS.",
        source_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-Los-Cabos_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
        gcs_pdf_uri="gs://bcs2050-bcs-raw/drive_sync/RS_BCS_2050/10_data_lake/01_Steering_Committee/04_Municipal_Planning_Authorities/2024_Ayuntamiento-Los-Cabos_Plan-Municipal-de-Desarrollo-2024-2027.pdf",
    ),
    _inst(
        instrument_id="INST-MUN-03008-MANUAL-CALLES-2025",
        name="Manual de Calles de Los Cabos 2025 (IMPLAN Los Cabos / NOM-004-SEDATU-2023)",
        instrument_type="MANUAL_TECNICO",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="movilidad_transporte",
        effective_year=2025,
        status="VIGENTE",
        summary=(
            "Manual municipal de diseño geométrico vial basado en NOM-004-SEDATU-2023: secciones transversales, "
            "banquetas, ciclovías, infraestructura verde pluvial, accesibilidad universal y transporte público."
        ),
        prelacion_note="Norma técnica municipal de diseño vial para autorizaciones de fraccionamiento y obra pública en Los Cabos.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/IMPLAN_LC_Manual_de_Calles_2025.pdf",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/IMPLAN_LC_Manual_de_Calles_2025.pdf",
    ),
    _inst(
        instrument_id="INST-MUN-03008-REE-ESTERO-SJC-2026",
        name="Segunda Actualización del Programa de Manejo REE Estero San José del Cabo (Cabildo 2026)",
        instrument_type="PROGRAMA_MANEJO_ANP",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="medio_ambiente_anp",
        effective_year=2026,
        status="VIGENTE",
        summary=(
            "Programa de Manejo aprobado por Cabildo (421 pp.) de la Reserva Ecológica Estatal Estero de San "
            "José del Cabo: zonificación ecológica del humedal, zona de amortiguamiento y control hidrológico-urbano."
        ),
        prelacion_note="Instrumento de conservación ecológica municipal/estatal vinculante frente a proyectos urbanos en la cuenca baja de SJC.",
        source_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/IMPLAN_LC_Programa_Manejo_REE_Estero_SJC_2026.pdf",
        gcs_pdf_uri="gs://bcs2050-intelligence-sandbox/docs/planning_fase2/IMPLAN_LC_Programa_Manejo_REE_Estero_SJC_2026.pdf",
    ),
    # =========================================================================
    # TIER 4: MUNICIPAL — LORETO (03009)
    # =========================================================================
    _inst(
        instrument_id="INST-MUN-03009-PMDU-2024",
        name="Programa Municipal de Desarrollo Urbano (PMDU) de Loreto (Febrero 2024)",
        instrument_type="PMDU",
        hierarchy_tier=4,
        scope_cvegeo="03009",
        sector="desarrollo_urbano",
        effective_year=2024,
        status="VIGENTE",
        summary=(
            "Instrumento rector de desarrollo urbano municipal de Loreto (221 pp.): diagnóstico territorial, "
            "estrategia urbana y articulación con el corredor turístico Loreto–Nopoló–Puerto Escondido."
        ),
        prelacion_note="Subordinado al POERBCS 2026, POEL Loreto 2014 y PN Bahía de Loreto.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=731b661f9885e0810fd0053ece08a7f85b670d48a93eb90667648f1e7d85cdca/2024-02_Ayuntamiento-Loreto_PMDU.pdf",
        silver_registro_id="03-009_ordenamiento_documento-2024-02-ayuntamiento-loreto-pmdu_ayto-loreto_202402#731b661f9885",
    ),
    _inst(
        instrument_id="INST-MUN-03009-POEL-2014",
        name="Programa de Ordenamiento Ecológico Local (POEL) de Loreto (BOGE No. 12, 12-03-2014)",
        instrument_type="POEL",
        hierarchy_tier=4,
        scope_cvegeo="03009",
        sector="ordenamiento_territorial",
        effective_year=2014,
        status="VIGENTE",
        summary=(
            "Ordenamiento ecológico local vigente decretado para Loreto (496 pp. en BOGE No. 12): UGAs "
            "municipales, criterios de regulación ecológica en sierra, valles, zona costera y corredores."
        ),
        prelacion_note="Vigente a escala municipal; debe observar las disposiciones concurrentes del POERBCS 2026.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=7e32dde2f64e01b302abb35de081bcc7d2da262314e2d0461eb93c7cce161eb4/2014-03-12_BOGE-BCS_No12-POEL-Loreto.pdf",
        silver_registro_id="03_normativa_documento-participantes_gob-bcs_20140312#7e32dde2f64e",
    ),
    _inst(
        instrument_id="INST-MUN-03009-PSDU-CONSULTA-2024",
        name="Actualización PSDU Loreto–Nopoló–Notrí–Puerto Escondido–Ligüí–Ensenada Blanca (Consulta Jul 2024)",
        instrument_type="PSDU",
        hierarchy_tier=4,
        scope_cvegeo="03009",
        sector="desarrollo_urbano",
        effective_year=2024,
        status="PROPUESTA_CONSULTA",
        summary=(
            "Memoria Técnica (308 pp.) de actualización del Programa Subregional de Desarrollo Urbano del "
            "corredor Loreto–Nopoló–Puerto Escondido (sometido a consulta pública en julio de 2024)."
        ),
        prelacion_note="Propuesta en consulta pública; mientras no se decrete en BOGE rige el PSDU 2007 bajo UGA BCS30AS.",
        source_uri="gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256=99a82478a41cf59300a626901aacd20615b22cb6e929d7049ef91c7ef6d9a837/2024-07_Ayuntamiento-Loreto_PSDU-Memoria-Tecnica-Consulta-Publica.pdf",
        silver_registro_id="03-009_ordenamiento_documento-psdu_ayto-loreto_202407#99a82478a41c",
    ),
    # =========================================================================
    # BRECHAS DOCUMENTALES EXPLÍCITAS (NO INVENTAR)
    # =========================================================================
    _inst(
        instrument_id="GAP-FED-PMDP-APIBCS",
        name="Brecha Transporte: PMDPs Portuarios (APIBCS/SEMAR) y Programas Maestros Aeroportuarios (GAP/ASA)",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=1,
        scope_cvegeo="03",
        sector="movilidad_transporte",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "No obran aún en el repositorio los Programas Maestros de Desarrollo Portuario (Pichilingue, "
            "Cabo San Lucas, San Carlos, Santa Rosalía, Puerto Escondido) ni los Programas Maestros de "
            "Desarrollo Aeroportuario (SJD, LAP, Loreto)."
        ),
        prelacion_note="Pendiente ingesta en Fase 2/3 desde apibcs.com.mx, SEMAR y AFAC/SICT (portal APIBCS sin PDFs directos detectados).",
        source_uri="BRECHA_FASE_2: APIBCS / SEMAR / AFAC",
    ),
    _inst(
        instrument_id="GAP-EST-MOVILIDAD-BCS",
        name="Brecha Estatal Movilidad: Programa Estatal de Movilidad y Transporte Público (SEPUIMM)",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=2,
        scope_cvegeo="03",
        sector="movilidad_transporte",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Ya fueron ingresadas las leyes vigentes (Ley de Movilidad y Seguridad Vial BCS y Ley de Transporte "
            "BCS), pero falta el Programa Estatal sectorial de Movilidad / Transporte Público emitido por el Ejecutivo."
        ),
        prelacion_note="Pendiente ingesta oficial desde SEPUIMM / BOGE cuando se disponga del PDF programático.",
        source_uri="BRECHA_FASE_2: sepuimm.bcs.gob.mx / BOGE",
    ),
    _inst(
        instrument_id="GAP-MUN-03008-PIMUS",
        name="Brecha Los Cabos: PIMUS, texto POEL 1995, Decreto 3ª Act. PDU 2040 y texto PPDU El Tezal",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=4,
        scope_cvegeo="03008",
        sector="movilidad_transporte",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Ya están indexados el Manual de Calles 2025 y el Programa de Manejo REE Estero SJC 2026; faltan aún "
            "el PIMUS completo de Los Cabos, el texto completo en BOGE del POEL 1995, el decreto definitivo de "
            "la 3ª Actualización del PDU 2040 y un documento textual del PPDU El Tezal (aviso nov 2026 es escaneo sin texto)."
        ),
        prelacion_note="Actualmente rige PDU 2040 2ª Actualización (2013), Manual de Calles 2025 y capas IMPLAN v3.",
        source_uri="BRECHA_FASE_2: implanloscabos.mx / finanzas.bcs.gob.mx (BOGE)",
    ),
    _inst(
        instrument_id="GAP-MUN-03003-PMDU-TEXTO",
        name="Brecha La Paz: Texto íntegro del PMDU La Paz 2024–2027 (356 pp.) y PIMUS La Paz",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=4,
        scope_cvegeo="03003",
        sector="desarrollo_urbano",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Solo obra el Acta de Cabildo de aprobación del PMDU La Paz (2024/2025); faltan el documento "
            "íntegro de 356 páginas, el texto BOGE completo del PSDU Todos Santos 2012 y el PIMUS La Paz."
        ),
        prelacion_note="Actualmente rige el PDUCP 2018 y los subregionales 2024 en el visor urbano.",
        source_uri="BRECHA_FASE_2: implan.lapaz.gob.mx / lapaz.gob.mx",
    ),
    _inst(
        instrument_id="GAP-MUN-03001-PDU",
        name="Brecha Comondú: PDUs de Centros de Población y Capas Vectoriales de Zonificación Urbana",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=4,
        scope_cvegeo="03001",
        sector="desarrollo_urbano",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Comondú cuenta con el PMDU Julio 2025 en texto, pero carece de Programas de Desarrollo Urbano de "
            "centros de población (Cd. Constitución, Cd. Insurgentes, Pto. San Carlos) y de capas vectoriales "
            "GIS de zonificación secundaria y catastro urbano."
        ),
        prelacion_note="Zonificación normativa disponible únicamente a escala estatal vía POERBCS 2026.",
        source_uri="BRECHA_FASE_2: Ayuntamiento de Comondú / SEPUIMM",
    ),
    _inst(
        instrument_id="GAP-MUN-03002-PMDU",
        name="Brecha Mulegé: PMDU / PDU Municipal (en Comisión Consultiva) y Capas GIS de Zonificación",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=4,
        scope_cvegeo="03002",
        sector="desarrollo_urbano",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Mulegé cuenta con PMD 2024–2027 y el Programa de Manejo de la RB El Vizcaíno, pero no existe en "
            "GCP un PMDU o PDU municipal decretado ni cartografía vectorial de zonificación urbana."
        ),
        prelacion_note="Rigen el POERBCS 2026 y la RB El Vizcaíno (POER BCS01PT).",
        source_uri="BRECHA_FASE_2: mulege.gob.mx / SEPUIMM",
    ),
    _inst(
        instrument_id="GAP-MUN-03009-PMD-GIS",
        name="Brecha Loreto: PMD 2024–2027, PSDU 2007 BOGE y Capas GIS de Zonificación Urbana",
        instrument_type="BRECHA_DOCUMENTAL",
        hierarchy_tier=4,
        scope_cvegeo="03009",
        sector="desarrollo_urbano",
        effective_year=None,
        status="BRECHA_DOCUMENTAL",
        summary=(
            "Loreto cuenta con PMDU feb-2024, POEL 2014 y consulta PSDU jul-2024, pero faltan el PMD 2024–2027, "
            "el texto histórico del PSDU 2007 en BOGE y las capas vectoriales de zonificación urbana."
        ),
        prelacion_note="Rigen PMDU 2024, POEL 2014, PN Bahía de Loreto y UGA BCS30AS del POERBCS 2026.",
        source_uri="BRECHA_FASE_2: transparencia.loreto.gob.mx / finanzas.bcs.gob.mx",
    ),
]

PLANNING_INSTRUMENTS_BY_ID: dict[str, dict[str, Any]] = {
    item["instrument_id"]: item for item in PLANNING_INSTRUMENTS_CATALOG
}

SECTOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ordenamiento_territorial": (
        "ordenamiento", "poer", "poetdu", "poel", "uga", "lgahotdu", "uso de suelo", "zonificacion",
        "ecologico", "ecological", "zoning", "land use", "spatial planning", "territorial",
        "pnd", "enot", "pnotdu", "plan nacional de desarrollo",
    ),
    "desarrollo_urbano": (
        "pmdu", "pducp", "ppdu", "psdu", "apsrdu", "pdu", "urbano", "urban", "cus", "cos",
        "infill", "densidad", "vivienda", "housing", "catastro", "desarrollo urbano", "centro de poblacion",
    ),
    "energia": (
        "energia", "energy", "electric", "sibcs", "simul", "pladese", "pamrnt", "prodesen",
        "sener", "cenace", "cfe", "solar", "bess", "subestacion", "transmision", "power", "grid",
    ),
    "movilidad_transporte": (
        "movilidad", "transporte", "vial", "carretera", "transpeninsular", "sict", "pimus",
        "puerto", "aeropuerto", "apibcs", "transit", "mobility", "transport", "road", "port", "airport",
        "manual de calles", "seguridad vial", "calles completas", "ciclovia", "banqueta", "jerarquia de la movilidad",
    ),
    "agua": (
        "agua", "hidric", "acuifero", "dma", "conagua", "veda", "desal", "swro", "ptar", "linea morada",
        "oomsapas", "tandeo", "water", "aquifer", "purple line", "sanitation", "reuso",
    ),
    "medio_ambiente_anp": (
        "anp", "conanp", "lgeepa", "leepa", "vizcaino", "sierra la laguna", "cabo pulmo",
        "bahia de loreto", "balandra", "estero", "humedal", "reserva ecologica", "conservacion",
        "duna", "manglar", "ramsar", "biodiversidad", "protected area", "conservation", "mia",
    ),
    "economia_circular_residuos": (
        "residuo", "basura", "economia circular", "relleno sanitario", "lgpgir", "lgec", "reciclaje",
        "waste", "circular economy", "landfill", "compost",
    ),
    "riesgos_clima": (
        "riesgo", "huracan", "ciclon", "inundacion", "marea", "cambio climatico", "peacc",
        "atlas", "resiliencia", "risk", "flood", "surge", "climate", "hazard",
    ),
    "desarrollo_administrativo": (
        "plan estatal", "plan municipal", "ped", "pmd", "gobernanza", "inversion", "presupuesto",
        "municipal development", "state development", "governance",
    ),
}

_MUNICIPALITY_TERMS: list[tuple[str, tuple[str, ...]]] = [
    ("03001", ("comondu", "ciudad constitucion", "insurgentes", "san carlos", "lopez mateos", "santo domingo", "03001")),
    ("03002", ("mulege", "santa rosalia", "guerrero negro", "vizcaino", "bahia tortugas", "03002")),
    ("03003", ("la paz", "lapaz", "todos santos", "el pescadero", "los barriles", "el sargento", "los planes", "03003")),
    ("03008", ("los cabos", "cabo san lucas", "san jose del cabo", "cabo pulmo", "la ribera", "tezal", "03008")),
    ("03009", ("loreto", "nopolo", "puerto escondido", "ligui", "03009")),
]


def _normalize_ascii(text: str) -> str:
    norm = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def normalize_scope_to_municipalities(scope_id: str, query: str = "") -> list[str]:
    """Resolve active scope_id plus any explicitly mentioned municipalities in the query."""
    codes: list[str] = []
    mapped = CORRIDOR_TO_MUN.get(scope_id, scope_id)
    if mapped in {"03001", "03002", "03003", "03008", "03009"}:
        codes.append(mapped)

    q_norm = _normalize_ascii(query)
    if q_norm:
        for mcode, terms in _MUNICIPALITY_TERMS:
            if any(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", q_norm) for t in terms):
                if mcode not in codes:
                    codes.append(mcode)
    return codes


def detect_planning_sectors(query: str) -> list[str]:
    """Detect relevant planning/regulatory sectors from an ES or EN query."""
    q_norm = _normalize_ascii(query)
    if not q_norm:
        return []
    scores: list[tuple[int, str]] = []
    for sector, keywords in SECTOR_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in q_norm)
        if hits > 0:
            scores.append((hits, sector))
    scores.sort(key=lambda item: (-item[0], item[1]))
    return [sec for _, sec in scores]


def _compact_instrument(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "instrument_id": item["instrument_id"],
        "name": item["name"],
        "instrument_type": item["instrument_type"],
        "hierarchy_tier": item["hierarchy_tier"],
        "tier_label": TIER_LABELS_ES.get(item["hierarchy_tier"], str(item["hierarchy_tier"])),
        "scope_cvegeo": item["scope_cvegeo"],
        "scope_name": MUNICIPALITY_NAMES.get(item["scope_cvegeo"], item["scope_cvegeo"]),
        "sector": item["sector"],
        "effective_year": item["effective_year"],
        "status": item["status"],
        "summary": item["summary"],
        "prelacion_note": item["prelacion_note"],
        "source_uri": item["source_uri"],
        "indexed_in_corpus": bool(item.get("silver_registro_id") or item.get("gcs_pdf_uri")),
    }


_CORE_ANCHOR_IDS: frozenset[str] = frozenset(
    {
        "INST-FED-LGAHOTDU-2016",
        "inst_poerbcs",
        "INST-EST-POETDU-BCS-2024",
        "INST-EST-LDU-BCS",
    }
)

_COMPANION_SECTORS: dict[str, tuple[str, ...]] = {
    "desarrollo_urbano": ("ordenamiento_territorial",),
    "ordenamiento_territorial": ("desarrollo_urbano", "medio_ambiente_anp"),
    "agua": ("medio_ambiente_anp", "ordenamiento_territorial"),
    "energia": ("ordenamiento_territorial",),
    "movilidad_transporte": ("desarrollo_urbano", "ordenamiento_territorial"),
}


def get_applicable_instruments(
    *,
    scope_id: str = "03",
    query: str = "",
    sectors: list[str] | None = None,
    include_gaps: bool = True,
    max_items: int = 24,
    language: str = "es",
) -> dict[str, Any]:
    """Return the hierarchical legal/planning cascade and explicit gaps for a scope and query."""
    muni_codes = normalize_scope_to_municipalities(scope_id, query=query)
    detected_sectors = list(sectors) if sectors else detect_planning_sectors(query)
    expanded_sectors = set(detected_sectors)
    if not sectors:
        for sec in detected_sectors:
            expanded_sectors.update(_COMPANION_SECTORS.get(sec, ()))

    # Decide scope filter: state-wide ("03") applies everywhere; municipal applies if in muni_codes
    # or if scope_id is state-level ("03") and no specific municipality was requested.
    include_all_munis = not muni_codes and scope_id in {"03", "03000", ""}

    matched_active: list[tuple[tuple[int, int, int, int, str], dict[str, Any]]] = []
    matched_gaps: list[tuple[tuple[int, int, str], dict[str, Any]]] = []

    for item in PLANNING_INSTRUMENTS_CATALOG:
        cve = item["scope_cvegeo"]
        in_scope = cve == "03" or include_all_munis or cve in muni_codes
        if not in_scope:
            continue

        sec = item["sector"]
        if sectors and sec not in sectors:
            continue

        is_gap = item["status"] == "BRECHA_DOCUMENTAL"
        if is_gap:
            if include_gaps:
                gap_sec_rank = 0 if (not detected_sectors or sec in expanded_sectors) else 1
                matched_gaps.append(((gap_sec_rank, item["hierarchy_tier"], item["instrument_id"].lower()), _compact_instrument(item)))
            continue

        is_exact_sector = not detected_sectors or sec in detected_sectors
        is_companion = sec in expanded_sectors
        is_anchor = item["instrument_id"] in _CORE_ANCHOR_IDS
        # Priority bands: 0=exact sector or anchor, 1=companion sector, 2=other sectors
        if is_exact_sector or (detected_sectors and is_anchor):
            band = 0
        elif is_companion:
            band = 1
        else:
            band = 2

        status_rank = 0 if item["status"] == "VIGENTE" else (1 if item["status"] in {"PROPUESTA_CONSULTA", "APROBADO_SIN_BOGE"} else 2)
        muni_rank = 0 if cve in muni_codes else 1
        anchor_rank = 0 if is_anchor else 1

        sort_key = (
            band,
            item["hierarchy_tier"],
            muni_rank if band <= 1 else 1,
            anchor_rank + status_rank * 2,
            item["instrument_id"].lower(),
        )
        matched_active.append((sort_key, _compact_instrument(item)))

    matched_active.sort(key=lambda pair: pair[0])
    matched_gaps.sort(key=lambda pair: pair[0])

    cascade = [obj for _, obj in matched_active[:max_items]]
    gaps = [obj for _, obj in matched_gaps]

    by_tier: dict[str, int] = {}
    by_sector: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for item in PLANNING_INSTRUMENTS_CATALOG:
        t_key = str(item["hierarchy_tier"])
        by_tier[t_key] = by_tier.get(t_key, 0) + 1
        by_sector[item["sector"]] = by_sector.get(item["sector"], 0) + 1
        by_status[item["status"]] = by_status.get(item["status"], 0) + 1

    return {
        "scope_id": scope_id,
        "municipality_codes": muni_codes,
        "detected_sectors": detected_sectors,
        "cascade": cascade,
        "total_applicable": len(matched_active),
        "gaps": gaps,
        "prelacion_rules": list(PRELACION_RULES_EN if language == "en" else PRELACION_RULES_ES),
        "summary_counts": {
            "total_catalog_records": len(PLANNING_INSTRUMENTS_CATALOG),
            "by_tier": by_tier,
            "by_sector": by_sector,
            "by_status": by_status,
        },
    }


def retrieve_instruments_by_jurisdiction_and_date(
    *,
    municipality_code: str,
    query: str = "",
    as_of_date: str | None = None,
    sectors: list[str] | None = None,
    language: str = "es",
) -> dict[str, Any]:
    """AI02 / TR10: Filter strictly by jurisdiction & effective date before ranking; never cross municipal borders."""
    target_year = 2026
    if as_of_date:
        try:
            target_year = int(str(as_of_date).strip()[:4])
        except ValueError:
            target_year = 2026

    muni = str(municipality_code or "").strip()
    if muni not in {"03001", "03002", "03003", "03008", "03009", "03"}:
        return {
            "municipality_code": muni,
            "as_of_date": as_of_date or "2026-12-04",
            "applicable_instruments": [],
            "draft_or_superseded": [],
            "documentary_gaps": [],
            "unresolved_applicability": [f"Jurisdicción '{muni}' no reconocida en BCS (03001–03009)."],
            "cross_municipality_isolated": True,
        }

    detected_sectors = list(sectors) if sectors else detect_planning_sectors(query)
    applicable: list[dict[str, Any]] = []
    draft_or_superseded: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    unresolved: list[str] = []

    for item in PLANNING_INSTRUMENTS_CATALOG:
        cve = str(item["scope_cvegeo"])
        # Strict isolation: federal/state ('03') or exact target municipality ONLY — never a neighbor
        if cve not in {"03", muni}:
            continue
        if detected_sectors and item["sector"] not in detected_sectors:
            continue

        eff_yr = int(item.get("effective_year") or 0)
        compact = {
            **_compact_instrument(item),
            "effective_for_query_date": eff_yr <= target_year if eff_yr > 0 else False,
            "query_target_year": target_year,
        }

        st = str(item["status"])
        if st == "BRECHA_DOCUMENTAL":
            gaps.append(compact)
            unresolved.append(f"Brecha documental en {item['sector']}: {item['name']}")
        elif st in {"PROPUESTA_CONSULTA", "APROBADO_SIN_BOGE", "SUPERSEDIDO", "RECHAZADO"}:
            draft_or_superseded.append(compact)
        elif eff_yr > target_year:
            compact["temporal_status"] = f"NO_VIGENTE_EN_{target_year}"
            draft_or_superseded.append(compact)
        else:
            applicable.append(compact)

    applicable.sort(key=lambda d: (0 if d["scope_cvegeo"] == muni else 1, d["hierarchy_tier"], -int(d.get("effective_year") or 0)))
    if muni != "03" and not any(x["scope_cvegeo"] == muni for x in applicable):
        unresolved.append(
            f"Sin instrumento municipal vigente filtrado para {MUNICIPALITY_NAMES.get(muni, muni)} en {target_year}; "
            "no se sustituye con normas de municipios vecinos."
        )

    return {
        "municipality_code": muni,
        "municipality_name": MUNICIPALITY_NAMES.get(muni, muni),
        "as_of_date": as_of_date or "2026-12-04",
        "target_year": target_year,
        "applicable_instruments": applicable,
        "draft_or_superseded": draft_or_superseded,
        "documentary_gaps": gaps,
        "unresolved_applicability": unresolved,
        "cross_municipality_isolated": True,
        "prelacion_rules": list(PRELACION_RULES_EN if language == "en" else PRELACION_RULES_ES),
    }
