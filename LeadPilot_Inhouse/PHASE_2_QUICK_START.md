# Phase 2 Quality Scores - Quick Start Guide

## What's New

Quality scores (0-100) are now displayed in the lead management interface with five-component scoring breakdown.

## Viewing Quality Scores

### In Lead List (`/leads`)
1. Navigate to "Lead Database" in sidebar
2. Look for new **QUALITY** column
3. Each lead shows:
   - **Colored badge** with score (0-100)
   - **Category label** (High Quality / Good / Average / Low Quality)
   - Color key:
     - 🟢 Green: High Quality (80-100)
     - 🔵 Blue: Good (60-79)
     - 🟠 Amber: Average (40-59)
     - 🔴 Red: Low Quality (0-39)

### In Lead Detail (`/leads/{id}`)
1. Click on any **business name** in the lead list
2. Opens dedicated detail page showing:
   - Overall score (0-100)
   - Category badge
   - Five-component breakdown:
     - Contact Validity Score
     - Business Relevance Score
     - Website Info Score
     - Service Opportunity Score
     - Data Completeness Score
   - Visual progress bars for each component
   - Scoring notes

## Understanding Quality Scores

### Overall Score (0-100)
Sum of five components, each 0-20:
- **80-100**: High Quality - Premium lead
- **60-79**: Good - Qualified prospect
- **40-59**: Average - Needs qualification
- **0-39**: Low Quality - Poor fit

### Five Components (Each 0-20)

| Component | Measures |
|-----------|----------|
| **Contact Validity** | Email/phone accuracy and completeness |
| **Business Relevance** | Match to target market/services |
| **Website Info** | Presence and quality of web presence |
| **Service Opportunity** | Likelihood of needing your service |
| **Data Completeness** | How much information is available |

### Example Scores
```
High Quality Lead (92/100):
  ├─ Contact Validity: 20/20 (Email + Phone verified)
  ├─ Business Relevance: 19/20 (Perfect category match)
  ├─ Website Info: 18/20 (Professional website)
  ├─ Service Opportunity: 20/20 (Clear need)
  └─ Data Completeness: 15/20 (Full business info)

Low Quality Lead (32/100):
  ├─ Contact Validity: 5/20 (Email only, unverified)
  ├─ Business Relevance: 4/20 (Weak match)
  ├─ Website Info: 3/20 (No web presence)
  ├─ Service Opportunity: 8/20 (Unclear need)
  └─ Data Completeness: 12/20 (Missing details)
```

## Using Quality Scores to Prioritize

### Recommended Workflow
1. **Sort by Quality Score** (highest first)
2. **High Quality (80-100)**: Immediate outreach
3. **Good (60-79)**: Standard follow-up
4. **Average (40-59)**: Qualification needed
5. **Low Quality (0-39)**: Archive or skip

### Bulk Actions
✓ Select leads by quality category
✓ Run AI audit on "Average" leads to improve scoring
✓ Focus outreach on "High Quality" and "Good" leads

## Technical Details

### Database Tables Used
- **lead_quality_scores**: Overall and component scores
- **intelligence_reports**: AI analysis (if available)
- **rejected_leads**: Rejection reasons (if applicable)

### API Endpoints
- `GET /leads` - List with quality scores
- `GET /leads/{id}` - Detail view with full breakdown

### Data Structure (Backend)
```python
quality_score = {
    "overall_score": 85,              # 0-100
    "category": "High Quality",       # Category
    "contact_validity": 18,           # 0-20
    "business_relevance": 17,         # 0-20
    "website_info": 16,               # 0-20
    "service_opportunity": 19,        # 0-20
    "data_completeness": 15,          # 0-20
    "notes": "Strong prospect..."     # Context
}
```

## Keyboard Shortcuts
- Click business name → Open detail view
- Back button → Return to list

## Frequently Asked Questions

**Q: Why is my lead showing "Unrated"?**  
A: Run AI audit (/intelligence) to calculate quality score

**Q: Can I edit quality scores manually?**  
A: Scores are auto-calculated. Re-run audit to update.

**Q: What affects the contact validity score?**  
A: Email/phone format, verification, and completeness

**Q: Where do component scores come from?**  
A: AI audit analyzes lead data across five dimensions

**Q: Can I filter by quality score?**  
A: Use the QUALITY column visual indicators to prioritize

**Q: Why did my quality score change?**  
A: Re-running audit updates scores based on new data

## Troubleshooting

**Quality scores not showing:**
1. Check that Lead Quality Audit has been run
2. Verify database tables are populated
3. Try reloading the page

**Wrong scores displayed:**
1. Run AI audit again to recalculate
2. Check scoring notes for explanation
3. Verify source data is correct

**Progress bars not showing:**
1. Clear browser cache
2. Ensure CSS loaded correctly
3. Try different browser

## Related Features

- **Lead Intelligence** (/intelligence) - Run AI audits
- **Lead Outreach** (/outreach) - Generate emails for high-quality leads
- **Campaign Manager** (/campaigns) - Track quality by campaign
- **Unified Inbox** (/inbox) - Track replies from quality leads

## Next Steps

1. **Review Quality Scores** - Check /leads page for scoring
2. **Prioritize Outreach** - Focus on High Quality leads
3. **Run AI Audits** - Improve Average-scored leads
4. **Track Results** - Monitor conversion by quality tier
5. **Optimize Campaigns** - Adjust targeting based on scores

---

**Version:** Phase 2 (Complete)  
**Last Updated:** 2024  
**Status:** Production Ready ✓
