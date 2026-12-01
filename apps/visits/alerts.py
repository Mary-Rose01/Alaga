"""Single source of truth for vital-sign alert thresholds."""


def vital_status(visit):
    """Return alert-level CSS tone ('normal'|'warning'|'critical'|'muted') for each vital."""
    if not visit:
        return {k: 'muted' for k in ('bp', 'weight', 'bmi', 'glucose', 'pain')}

    sys_bp, dia_bp = visit.systolic_bp, visit.diastolic_bp
    if sys_bp is None and dia_bp is None:
        bp_tone = 'muted'
    elif (sys_bp is not None and sys_bp >= 160) or (dia_bp is not None and dia_bp >= 100):
        bp_tone = 'critical'
    elif (
        (sys_bp is not None and (sys_bp >= 140 or sys_bp < 90))
        or (dia_bp is not None and dia_bp >= 90)
    ):
        bp_tone = 'warning'
    else:
        bp_tone = 'normal'

    weight_tone = 'normal' if visit.weight_kg is not None else 'muted'

    bmi_val = visit.bmi
    if bmi_val is None:
        bmi_tone = 'muted'
    elif bmi_val < 16.0 or bmi_val >= 35.0:
        bmi_tone = 'critical'
    elif bmi_val < 18.5 or bmi_val >= 25.0:
        bmi_tone = 'warning'
    else:
        bmi_tone = 'normal'

    glu = visit.blood_glucose_mgdl
    if glu is None:
        glu_tone = 'muted'
    elif glu >= 200 or glu < 70:
        glu_tone = 'critical'
    elif glu >= 140 or (visit.glucose_type == 1 and glu >= 126):
        glu_tone = 'warning'
    else:
        glu_tone = 'normal'

    pain = visit.pain_score
    if pain is None:
        pain_tone = 'muted'
    elif pain >= 7:
        pain_tone = 'critical'
    elif pain >= 4:
        pain_tone = 'warning'
    else:
        pain_tone = 'normal'

    return {
        'bp': bp_tone,
        'weight': weight_tone,
        'bmi': bmi_tone,
        'glucose': glu_tone,
        'pain': pain_tone,
    }


def evaluate_visit_alerts(visit):
    """Derive (alert_level, alert_reasons) from recorded vitals."""
    tones = vital_status(visit)
    reasons = []
    bp_display = f"{visit.systolic_bp if visit.systolic_bp is not None else '—'}/{visit.diastolic_bp if visit.diastolic_bp is not None else '—'}"
    if tones['bp'] == 'critical':
        reasons.append(f'Critical blood pressure ({bp_display})')
    elif tones['bp'] == 'warning':
        reasons.append(f'Elevated/low blood pressure ({bp_display})')

    if tones['bmi'] == 'critical':
        reasons.append(f'Critical BMI ({visit.bmi})')
    elif tones['bmi'] == 'warning':
        reasons.append(f'Abnormal BMI ({visit.bmi})')

    if tones['glucose'] == 'critical':
        reasons.append(f'Critical blood glucose ({visit.blood_glucose_mgdl} mg/dL)')
    elif tones['glucose'] == 'warning':
        reasons.append(f'Elevated blood glucose ({visit.blood_glucose_mgdl} mg/dL)')

    if tones['pain'] == 'critical':
        reasons.append(f'Severe pain score ({visit.pain_score}/10)')
    elif tones['pain'] == 'warning':
        reasons.append(f'Moderate pain score ({visit.pain_score}/10)')

    if visit.oxygen_saturation is not None and visit.oxygen_saturation < 90:
        reasons.append(f'Critical low oxygen saturation ({visit.oxygen_saturation}%)')
        return 'Critical', '; '.join(reasons)
    if visit.oxygen_saturation is not None and visit.oxygen_saturation < 95:
        reasons.append(f'Low oxygen saturation ({visit.oxygen_saturation}%)')

    if 'critical' in tones.values():
        return 'Critical', '; '.join(reasons)
    if 'warning' in tones.values() or reasons:
        return 'Warning', '; '.join(reasons)
    return '', ''
