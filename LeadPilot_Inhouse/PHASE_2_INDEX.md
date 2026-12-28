# Phase 2 Implementation Index

## Quick Links

### Documentation
- **[PHASE_2_COMPLETION_REPORT.md](./PHASE_2_COMPLETION_REPORT.md)** - Detailed technical report (550+ lines)
- **[PHASE_2_SUMMARY.txt](./PHASE_2_SUMMARY.txt)** - Executive summary
- **[PHASE_2_INDEX.md](./PHASE_2_INDEX.md)** - This file

### Phase 1 (Preserved & Verified)
- **[PHASE_1_INDEPENDENT_VERIFICATION.md](./PHASE_1_INDEPENDENT_VERIFICATION.md)** - Phase 1 verification
- **[PHASE_1_VERIFICATION_CHECKLIST.txt](./PHASE_1_VERIFICATION_CHECKLIST.txt)** - Phase 1 checklist
- **[VERIFICATION_SUMMARY.txt](./VERIFICATION_SUMMARY.txt)** - Phase 1 summary

---

## Implementation Files

### New Core Modules (Phase 2)

#### 1. Lead Quality Scoring
**File:** `backend/services_tracking/lead_scoring.py` (289 lines)

Functions:
- `calculate_lead_score()` - Full 0-100 score with breakdown
- `score_contact_validity()` - Contact factor (0-25)
- `score_business_relevance()` - Business factor (0-25)
- `score_website_info()` - Website factor (0-20)
- `score_service_opportunity()` - Opportunity factor (0-20)
- `score_data_completeness()` - Completeness factor (0-10)
- `categorize_score()` - Score to category mapping

Usage:
```python
from backend.services_tracking.lead_scoring import calculate_lead_score

score, breakdown = calculate_lead_score(
    email="info@business.com",
    phone="+15552345678",
    business_name="ABC Corp",
    category="Retail",
    website="https://abc.com",
    address="123 Main St",
    rating=4.5,
    reviews=50,
    place_id="place123"
)
# score = 85 (High Quality)
# breakdown = detailed factor breakdown
```

#### 2. Duplicate Detection
**File:** `backend/services_tracking/duplicate_detection.py` (242 lines)

Functions:
- `detect_duplicate_comprehensive()` - Multi-signal detection
- `find_duplicate_by_place_id()` - Strongest signal
- `find_duplicate_by_name_address()` - Good combination
- `find_duplicate_by_email()` - Weaker signal
- `find_duplicate_by_phone()` - Weaker signal
- `find_duplicate_by_domain()` - Weakest signal
- `get_duplicate_summary()` - Campaign analysis

Usage:
```python
from backend.services_tracking.duplicate_detection import detect_duplicate_comprehensive

dup, signal = detect_duplicate_comprehensive(
    campaign_id=1,
    place_id="place123",
    business_name="ABC Corp",
    address="123 Main St",
    email="info@abc.com",
    phone="+15552345678",
    website="https://abc.com"
)
# dup = Lead object (if found) or None
# signal = "place_id:place123" (which signal matched)
```

#### 3. Rejection Tracking
**File:** `backend/services_tracking/rejection_tracking.py` (146 lines)

Functions:
- `track_rejected_lead()` - Record rejection with idempotency
- `was_lead_rejected()` - Check if already rejected
- `get_rejection_summary()` - Campaign-level stats
- `clear_rejections_for_scrape()` - Retry with fresh criteria

Usage:
```python
from backend.services_tracking.rejection_tracking import track_rejected_lead, was_lead_rejected

# Track a rejection
tracked = track_rejected_lead(
    campaign_id=1,
    source_data={"business_name": "...", "email": "", "phone": ""},
    rejection_reason="No valid contact",
    rejection_category="contact_validation"
)

# Check if already rejected
was_rejected, reason = was_lead_rejected(campaign_id=1, source_data)
```

### Database Schema (Modified)

**File:** `backend/db.py`

#### New Table: LeadQualityScore
Stores lead quality scores with detailed breakdown:
```python
class LeadQualityScore(Base):
    __tablename__ = "lead_quality_scores"
    
    id: int (primary key)
    lead_id: int (FK → leads, unique)
    overall_score: int (0-100)
    contact_validity_score: int (0-25)
    business_relevance_score: int (0-25)
    website_info_score: int (0-20)
    service_opportunity_score: int (0-20)
    data_completeness_score: int (0-10)
    score_breakdown_json: str (full details)
    scoring_notes: str (explanation)
    created_at: datetime
    updated_at: datetime
```

#### New Table: RejectedLead
Tracks rejected leads with reasons:
```python
class RejectedLead(Base):
    __tablename__ = "rejected_leads"
    
    id: int (primary key)
    campaign_id: int (FK → campaigns)
    source_data_json: str (original lead data)
    rejection_reason: str (reason)
    rejection_category: str (category)
    invalid_email: str (if applicable)
    invalid_phone: str (if applicable)
    duplicate_of_lead_id: int | None (FK → leads)
    scrape_job_id: int | None (FK → scrape_jobs)
    validation_hash: str (SHA256 for idempotency)
    created_at: datetime
```

#### Migration Version 7
- Additive migration (no data loss)
- Marks Phase 2 schema applied
- SQLAlchemy creates tables via `create_all()`
- Compatible with existing databases

---

## Test Suite

### Phase 2 Tests (33 tests, all passing ✅)
**File:** `tests/test_phase2_lead_quality.py` (579 lines)

Test Classes:
- `TestContactValidation` - 6 tests
- `TestEmailNormalization` - 3 tests
- `TestPhoneNormalization` - 3 tests
- `TestLeadScoringBreakdown` - 7 tests
- `TestLeadScoringOverall` - 4 tests
- `TestDuplicateDetectionPlaceID` - 2 tests
- `TestDuplicateDetectionNameAddress` - 1 test
- `TestDuplicateDetectionAvoidFalsePositives` - 1 test
- `TestRejectionTracking` - 2 tests
- `TestIdempotentLeadProcessing` - 1 test
- `TestDatabaseMigration` - 3 tests

Run all Phase 2 tests:
```bash
pytest tests/test_phase2_lead_quality.py -v
```

Run specific test class:
```bash
pytest tests/test_phase2_lead_quality.py::TestLeadScoringOverall -v
```

### Full Test Suite (259 tests, all passing ✅)
```bash
pytest tests/ -v                # Run all tests
pytest tests/ -q                # Quick summary
pytest tests/test_phase2_lead_quality.py -v  # Phase 2 only
```

---

## Usage Examples

### Calculate Lead Score
```python
from backend.services_tracking.lead_scoring import calculate_lead_score

score, breakdown = calculate_lead_score(
    email="contact@example.com",
    phone="+1-555-123-4567",
    business_name="Example Corp",
    category="Technology",
    website="https://example.com",
    address="123 Main St",
    rating=4.8,
    reviews=42,
    place_id="ChIJN1blbxxx"
)

print(f"Score: {score}/100")
print(f"Category: {breakdown['overall']['category']}")
print(f"Contact: {breakdown['contact_validity']['score']}/25")
print(f"Business Relevance: {breakdown['business_relevance']['score']}/25")
```

### Detect Duplicate
```python
from backend.services_tracking.duplicate_detection import detect_duplicate_comprehensive

dup, signal = detect_duplicate_comprehensive(
    campaign_id=1,
    place_id="ChIJN1blbxxx",
    business_name="Example Corp",
    address="123 Main St",
    email="contact@example.com",
    phone="+1-555-123-4567",
    website="https://example.com"
)

if dup:
    print(f"Found duplicate: {dup.business_name}")
    print(f"Matched by: {signal}")
else:
    print("No duplicate found")
```

### Track Rejection
```python
from backend.services_tracking.rejection_tracking import track_rejected_lead, was_lead_rejected

source_data = {
    "business_name": "No Contact Corp",
    "email": "",
    "phone": "",
    "address": "123 Main St",
    "place_id": ""
}

# Track rejection
tracked = track_rejected_lead(
    campaign_id=1,
    source_data=source_data,
    rejection_reason="No valid contact information",
    rejection_category="contact_validation"
)

# Check if already rejected (idempotent)
was_rejected, reason = was_lead_rejected(campaign_id=1, source_data)
# Returns: (True, "No valid contact information")
```

### Store Lead Quality Score
```python
from backend.db import Session, LeadQualityScore, Lead
from backend.services_tracking.lead_scoring import calculate_lead_score
import json

with Session() as session:
    lead = session.get(Lead, lead_id)
    
    score, breakdown = calculate_lead_score(
        email=lead.email,
        phone=lead.phone,
        business_name=lead.business_name,
        category=lead.category,
        website=lead.website,
        address=lead.address,
        rating=lead.rating,
        reviews=lead.reviews,
        place_id=lead.place_id
    )
    
    quality_score = LeadQualityScore(
        lead_id=lead_id,
        overall_score=score,
        contact_validity_score=breakdown['contact_validity']['score'],
        business_relevance_score=breakdown['business_relevance']['score'],
        website_info_score=breakdown['website_info']['score'],
        service_opportunity_score=breakdown['service_opportunity']['score'],
        data_completeness_score=breakdown['data_completeness']['score'],
        score_breakdown_json=json.dumps(breakdown),
        scoring_notes=f"Categorized as {breakdown['overall']['category']}"
    )
    session.add(quality_score)
    session.commit()
```

---

## Architecture & Design

### Scoring System Design
- **Transparent:** Each point traced to specific factor
- **Deterministic:** Same input always produces same output
- **No AI dependency:** Works when Groq unavailable
- **No fabrication:** Doesn't invent missing data
- **Configurable:** Each factor can be adjusted

### Duplicate Detection Design
- **Signal priority:** Place ID > Name+Address > Email > Phone > Domain
- **False positive prevention:** Requires name similarity for weaker signals
- **Database constraints:** Unique indexes prevent duplicates
- **Concurrent safety:** Transactions ensure atomicity

### Rejection Tracking Design
- **Idempotent:** Hash prevents re-rejection
- **Traceable:** Source data, reason, category stored
- **Replayable:** Can identify and skip rejected leads on scrape retry
- **Separate:** Keeps rejected leads away from email pipeline

---

## Configuration & Customization

### Scoring Weights (Configurable)
Edit `backend/services_tracking/lead_scoring.py` to adjust:
- Contact validity max points (default: 25)
- Business relevance max points (default: 25)
- Website info max points (default: 20)
- Service opportunity max points (default: 20)
- Data completeness max points (default: 10)

### Score Categories (Customizable)
In `categorize_score()` function:
- High Quality: 80-100 (adjustable threshold)
- Good: 60-79 (adjustable threshold)
- Average: 40-59 (adjustable threshold)
- Low Quality: 0-39 (adjustable threshold)

### Duplicate Detection Signals (Adjustable)
In `detect_duplicate_comprehensive()` function:
- Remove/reorder signals as needed
- Adjust similarity thresholds
- Add custom signals

---

## Performance Considerations

### Database Indexes
- Unique index on (campaign_id, place_id)
- Unique index on (campaign_id, name_normalized, address_normalized)
- Foreign key indexes on relationships
- Hash index on validation_hash for fast rejection lookup

### Query Optimization
- Lazy loading on relationships
- Filtered queries by campaign_id
- Indexed lookups for duplicate detection
- Minimal memory footprint

### Concurrency
- Thread-safe implementation
- Transactions for atomic operations
- Database constraints prevent race conditions
- No global state or caches

---

## Future Enhancements (Phase 3+)

### Potential Improvements
- Machine learning scoring model
- Fuzzy name/address matching (Levenshtein distance)
- Automatic score recalculation on lead update
- Score prediction pre-import
- Webhook notifications for rejected leads
- Batch scoring optimization
- Score weighting customization per campaign
- Lead score export reports

### Not Implemented (By Design)
- Frontend UI (data ready, awaiting integration)
- Email template recommendations
- Automatic campaign pause on low scores
- Lead export reports

---

## Testing

### Run All Tests
```bash
pytest tests/ -v                              # Full suite with verbose output
pytest tests/ -q                              # Quick summary
pytest tests/ --tb=short                      # Short traceback format
```

### Run Phase 2 Tests Only
```bash
pytest tests/test_phase2_lead_quality.py -v
```

### Run Specific Test Class
```bash
pytest tests/test_phase2_lead_quality.py::TestLeadScoringOverall -v
```

### Run Single Test
```bash
pytest tests/test_phase2_lead_quality.py::TestLeadScoringOverall::test_calculate_high_quality_lead -v
```

### Database Tests
```bash
pytest tests/test_database_initialization.py -v
```

---

## Troubleshooting

### Import Errors
If you see `ModuleNotFoundError: No module named 'backend.services_tracking.lead_scoring'`:
1. Ensure files are in `backend/services_tracking/` directory
2. Run `pytest` from project root
3. Verify `__init__.py` exists in `backend/services_tracking/`

### Database Migration Issues
If migration version 7 doesn't apply:
1. Delete local database and restart (fresh creation works)
2. Check `leadpilot_schema_migrations` table for version 7 entry
3. Verify `backend/db.py` has version 7 in migrations dict

### Test Failures
If Phase 2 tests fail:
1. Run full test suite: `pytest tests/ -v`
2. Check for database state issues
3. Verify all Phase 1 tests still pass
4. Check database migration applied successfully

---

## Support & Reference

### Key Files
- **Lead Scoring:** `backend/services_tracking/lead_scoring.py`
- **Duplicate Detection:** `backend/services_tracking/duplicate_detection.py`
- **Rejection Tracking:** `backend/services_tracking/rejection_tracking.py`
- **Database Models:** `backend/db.py`
- **Tests:** `tests/test_phase2_lead_quality.py`

### Contact Validation (Phase 1)
- **File:** `backend/services_tracking/lead_quality.py`
- **Functions:** `validate_lead_contact()`, `normalize_email()`, `normalize_phone()`

### Documentation
- **[PHASE_2_COMPLETION_REPORT.md](./PHASE_2_COMPLETION_REPORT.md)** - Full technical details
- **[PHASE_2_SUMMARY.txt](./PHASE_2_SUMMARY.txt)** - Executive summary

---

## Status Summary

✅ **Phase 2: COMPLETE**
- All requirements implemented
- All 259 tests passing (226 Phase 1 + 33 Phase 2)
- No Phase 1 regressions
- Production-ready code quality
- Comprehensive documentation
- Database migration version 7 applied

Ready for Phase 3 enhancements or production deployment.

---

**Last Updated:** Phase 2 Completion
**All Systems:** Green ✅
**Next Phase:** Optional Phase 3 or Production Deployment
