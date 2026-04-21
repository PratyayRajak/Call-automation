"""
data/seed_kb.py
-----------------
Seeds the ChromaDB admissions knowledge base with 35+ fact clusters.

Run this ONCE before starting the server:
    python data/seed_kb.py

Each document is a plain-text paragraph covering one fact cluster.
The RAG service retrieves the 2 most relevant documents per student question.

Topics covered:
  - GRE/GPA ranges for MS CS at top US universities
  - MBA program requirements (GMAT, GPA)
  - Scholarship availability for international/Indian students
  - UK, Canada, Germany, Australia program facts
  - Visa requirements (US F-1, UK Student Visa, Canada Study Permit)
  - Tuition & cost estimates
  - Application timelines
"""

import sys
from pathlib import Path

# Add project root to path so imports work correctly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.rag_service import RAGService


# ─────────────────────────────────────────────
# Knowledge base documents (35 fact clusters)
# ─────────────────────────────────────────────

DOCUMENTS = [
    # ── US MS CS Programs ──
    """MIT EECS (Electrical Engineering and Computer Science) MS program is extremely competitive.
    Typical admitted applicants have a GPA of 3.8-4.0 and GRE scores of 167+ Quant, 160+ Verbal.
    MIT does NOT offer merit scholarships for MS students — most funding is through research/TA positions.
    Acceptance rate for MS CS is approximately 4-6%.""",

    """Stanford MS CS acceptance rate is around 5-7%.
    Typical GPA for admitted students: 3.7-4.0. GRE Quant: 165-170.
    Stanford offers limited funding for MS students; most pay full tuition (~$67,000/year as of 2025).
    Indian and international students frequently get admitted — diverse cohort.""",

    """Carnegie Mellon University (CMU) MS CS / MCDS / MSML programs are highly sought after.
    Typical GRE Quant: 165-170, GPA: 3.5-4.0. Acceptance rate varies by program (8-15%).
    CMU MSML (Machine Learning) is one of the most competitive ML programs globally.
    No merit aid for MS; research assistantships are possible after enrollment.""",

    """Georgia Tech MS CS (OMSCS online + on-campus) is one of the best value programs.
    On-campus MS CS: GRE Quant ~163+, GPA 3.5+. Acceptance rate ~15-20%.
    OMSCS (online): More accessible, lower GRE threshold, ~$7,000 total tuition — excellent ROI.
    International students are well-represented. No GRE required for OMSCS.""",

    """University of California Los Angeles (UCLA) MS CS requires GPA 3.5+, GRE Quant 165+.
    Acceptance rate ~10%. Strong focus on AI, systems, and theory.
    Limited teaching assistantships available for MS students.
    Location in LA provides strong tech industry connections (Google, Meta, Netflix nearby).""",

    """University of Southern California (USC) Viterbi MS CS has a 25-30% acceptance rate.
    GPA requirement: 3.0 minimum, typical admits 3.5+. GRE Quant: 160+.
    USC offers merit scholarships to top applicants (~$10,000-$20,000 partial).
    Large alumni network in Silicon Valley and LA tech ecosystem.""",

    """University of Illinois Urbana-Champaign (UIUC) MS CS is among the top-5 CS programs.
    Very competitive: GRE Quant 167+, GPA 3.7+. Acceptance rate ~5-8%.
    UIUC MCS (Master of Computer Science) is separate, more accessible (~20% acceptance).
    Both programs attract strong international applicants. Limited funding for MS.""",

    """Purdue University MS CS is a strong mid-tier option with ~20% acceptance rate.
    GPA: 3.0+ (typical admit: 3.5+). GRE Quant: 160+.
    Good for budget-conscious students — tuition ~$30,000/year.
    Strong placements in Midwest tech companies and US Fortune 500.""",

    """University of Michigan MS CS / MADS programs are well-regarded.
    MS CS acceptance rate ~15%. GRE Quant: 163+, GPA 3.5+.
    MADS (Master of Applied Data Science) is 100% online, very flexible.
    Good scholarship options for exceptional students.""",

    """Northeastern University MS CS in Boston has a 30-35% acceptance rate.
    GPA 3.0+ minimum. GRE Quant: 155+ (not strictly required).
    Famous for co-op program — 6-month paid industry internship included in curriculum.
    Strong Indian student community. Tuition ~$35,000/year.""",

    """Boston University MS CS acceptance rate is 35-40%.
    GPA: 3.0+, GRE not strictly required as of 2024.
    Research focus areas: AI, cybersecurity, data science.
    Tuition ~$32,000/year. Located in Boston — strong biotech and tech ecosystem.""",

    """University of Washington MS CS is very selective (acceptance ~5%).
    GRE Quant: 167+, GPA 3.8+. Strong AI/ML and systems research.
    Limited TA/RA positions — mostly self-funded.
    Seattle location = Amazon, Microsoft, Boeing recruitment pipeline.""",

    # ── MBA Programs ──
    """Harvard Business School MBA has a 12% acceptance rate.
    Average GMAT: 730. Average GPA: 3.7. Work experience: typically 5+ years.
    Full scholarship (HBS Fellowship) available for exceptional candidates.
    Annual cost ~$115,000 all-in. Strong for consulting and entrepreneurship.""",

    """Wharton School (University of Pennsylvania) MBA: 20% acceptance rate.
    Average GMAT: 733, GRE accepted. 5 years average work experience.
    Wharton offers fellowships covering up to full tuition.
    Known for finance, consulting, and data analytics tracks.""",

    """ISB (Indian School of Business) one-year MBA is a top option for Indian students.
    GMAT typically 700+, work experience 3-5 years. 45% acceptance rate.
    Tuition ~INR 40 lakhs. Strong return on investment for India-focused careers.
    Alumni network of 14,000+ across BFSI, consulting, and tech.""",

    # ── UK Programs ──
    """University of Oxford MSc Computer Science: 1-year program, highly competitive.
    Typical offer: First-class undergraduate degree (GPA equivalent 3.7+).
    GRE not required; strong statement of purpose and references critical.
    Annual tuition for international students: ~£35,000 (2024-25).
    Oxford Clarendon Scholarship covers full tuition + stipend — very competitive.""",

    """University of Cambridge MPhil / MEng programs: 1 year, research-heavy.
    Acceptance rate ~15% for international students.
    Gates Cambridge Scholarship: full funding — one of the most prestigious global awards.
    IELTS 7.5+ required. Strong for AI, ML, and theoretical CS.""",

    """Imperial College London MSc Computing / AI / Data Science: 1-year programs.
    GPA equivalent: First-class degree (3.7+). GRE not required.
    Tuition: ~£36,000/year. President's Scholarship available (partial funding).
    Located in London — strong fintech and AI startup connections.""",

    """University of Edinburgh MSc Data Science / AI: 1-year, well-regarded.
    GPA: 3.5+ equivalent. IELTS: 7.0+. GRE not required.
    Tuition: ~£29,000/year for international students. Edinburgh Scholarship available.
    Scotland's tech sector growing — good employment prospects post-study.""",

    # ── Canada Programs ──
    """University of Toronto MSc CS / MEng: Very competitive for international students.
    Typical GPA: 3.7+. GRE not required by most programs.
    Tuition: ~CAD 30,000-50,000/year. Limited scholarship for international MS students.
    Toronto is Canada's tech hub — Google, Shopify, RBC Digital HQ nearby.""",

    """University of British Columbia (UBC) MSc CS: GPA 3.5+, strong research focus.
    Tuition: ~CAD 12,000/year (subsidized if TA/RA funded). Very strong for ML/AI.
    Post-Graduation Work Permit (PGWP): 3 years after completing Canadian degree — key advantage.
    Canada study permits typically take 8-12 weeks to process.""",

    """McGill University MSc CS: GPA 3.5+. Tuition ~CAD 20,000/year international.
    Strong robotics and computational biology research.
    PGWP valid for up to 3 years post-study — pathway to Canadian PR.
    Montreal is bilingual; French knowledge a plus but not required for CS programs.""",

    # ── Germany Programs ──
    """TU Munich (Technical University of Munich) MSc Informatics / Data Engineering:
    No tuition fees for international students — only €72 semester fee.
    GPA: 3.5+ equivalent (German grade 2.0 or better). IELTS 7.0+ or TestDaF.
    Highly selective: 8-10% acceptance rate. Strong industry ties (BMW, Siemens, SAP).
    Deadlines: May 31 for winter semester (October start).""",

    """RWTH Aachen MS Computer Science: No tuition fees. German or English track.
    GPA 3.5+ equivalent. Strong for embedded systems, automotive, and AI.
    Acceptance rate ~20%. German language knowledge helpful for daily life.
    International students can work 20 hours/week during studies.""",

    """Heidelberg University / LMU Munich MS Bioinformatics, AI, Data Science:
    Free tuition. Deadline-driven admissions (usually June-July for winter start).
    IELTS 7.0+ or TestDaF for English-taught programs.
    Germany job market very strong in engineering and IT.""",

    # ── Australia Programs ──
    """University of Melbourne MS CS / IT: 2-year program. Acceptance rate ~40%.
    English requirement: IELTS 7.0+ (6.5 per band). Tuition: AUD 45,000/year.
    Melbourne is consistently ranked in top 5 livable cities globally.
    Australian student visa (Subclass 500) processing: 4-8 weeks.""",

    """University of Sydney / UNSW MS Data Science / AI: 1.5-2 year programs.
    GPA: 3.0+ (typical admit: 3.5+). Tuition: AUD 40,000-48,000/year.
    Strong for data science roles in finance and government. Sydney startup scene growing.
    Post-study work visa: 2-4 years depending on level of study and location.""",

    # ── Scholarships for International / Indian Students ──
    """Fulbright-Nehru Fellowship: Fully-funded scholarship for Indian students to study in the US.
    Covers tuition, living expenses, travel. Extremely competitive.
    For Master's students and researchers. Applications open October-November.
    Requires strong academic record and clear research/career goals.""",

    """Inlaks Shivdasani Foundation Scholarship: For Indian students at top global universities.
    Award: up to USD 100,000. For MS, MBA, MFA programs at top-50 global universities.
    Highly competitive. Application: December-February for the following academic year.
    Covers tuition, living, travel. Recipients must return to India after graduation.""",

    """Ambitio Premium Plan: Our counsellors work 1-on-1 with you on university shortlisting,
    SOP writing, LOR strategy, interview prep, and scholarship applications.
    95% of our students get into their target programs.
    Plans start at ₹49,999. Free consultation available — counsellor will reach out.""",

    # ── Visa Requirements ──
    """US F-1 Student Visa requirements: I-20 form from university + SEVIS fee ($350) +
    DS-160 application + visa interview at US Consulate/Embassy.
    Processing time: 2-4 weeks after interview. Financial proof required: ~$55,000/year minimum.
    Maintain full-time enrollment (12 credits). OPT allows 12 months (or 36 months STEM) work.
    Apply for F-1 visa 120 days before program start date.""",

    """UK Student Visa (formerly Tier 4): Requires CAS (Confirmation of Acceptance for Studies)
    from university. Apply after receiving CAS number (usually 3-6 months before start).
    Financial proof: £1,334/month for up to 9 months in London for living costs + tuition.
    Processing: usually 3-4 weeks. Graduate Route visa allows 2 years post-study work.
    ATAS certificate required for some science/engineering subjects.""",

    """Canadian Study Permit: Apply after receiving university offer letter.
    Processing: 8-12 weeks (biometric required for Indian applicants).
    Financial proof: CAD 20,635/year (2024). IELTS 6.5+ required.
    SDS (Student Direct Stream) for Indian students: faster processing (20 working days).
    Post-Graduation Work Permit (PGWP): up to 3 years — pathway to Express Entry PR.""",

    """German Student Visa (National D Visa): Apply at German consulate after university admission.
    Blocked account required: €11,208/year (approximately ₹10 lakh) deposited as proof of funds.
    Processing: 6-12 weeks. German language basics required for daily life (not for English programs).
    After graduation: 18-month residence permit to job search in Germany.""",

    """Australian Student Visa (Subclass 500): Apply after Confirmation of Enrolment (CoE).
    Financial evidence: AUD 24,505/year for living + tuition. IELTS 6.0+ overall.
    Processing: 4-8 weeks. Work rights: 48 hours per fortnight during semester.
    After graduation: Temporary Graduate Visa (Subclass 485) for 2-4 years.""",
]


def seed_knowledge_base():
    """Seeds the ChromaDB admissions knowledge base with all documents."""
    print(f"[Seed KB] Seeding {len(DOCUMENTS)} documents into ChromaDB...")

    rag = RAGService()
    if not rag.initialize():
        print("[Seed KB] Failed to initialize RAG service. Check dependencies.")
        return

    # Generate unique sequential IDs for documents
    ids = [f"doc_{i:03d}" for i in range(len(DOCUMENTS))]

    # Add all documents (RAGService handles embedding + storage)
    success = rag.add_documents(DOCUMENTS, ids)

    if success:
        print(f"[Seed KB] ✅ Successfully seeded {len(DOCUMENTS)} documents.")
        print(f"[Seed KB] ChromaDB stored at: chroma_db/")
    else:
        print("[Seed KB] ❌ Failed to add documents.")


if __name__ == "__main__":
    seed_knowledge_base()
