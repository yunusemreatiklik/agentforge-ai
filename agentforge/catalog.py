"""Synthetic demo catalog; no claims about actual retailers or medical outcomes."""
PRODUCTS = [
    dict(id='cool-gel', name='Cool Gel Balance', price=649, firmness=6, cooling=9, motion=8, support=8, pressure=9),
    dict(id='classic-pocket', name='Studio Classic Pocket', price=429, firmness=7, cooling=6, motion=7, support=8, pressure=7),
    dict(id='cloud-foam', name='Cloud Memory Foam', price=549, firmness=4, cooling=5, motion=9, support=7, pressure=9),
    dict(id='firm-hybrid', name='Firm Hybrid', price=749, firmness=9, cooling=8, motion=7, support=9, pressure=5),
]

def rank_products(budget: int, firmness: int, hot: bool, motion_sensitive: bool, position: str):
    weights = {'support': .25, 'pressure': .20, 'firmness': .20, 'cooling': .15, 'motion': .20}
    if hot:
        weights['cooling'] += .10; weights['support'] -= .05; weights['firmness'] -= .05
    if motion_sensitive:
        weights['motion'] += .05; weights['pressure'] -= .05
    ranked = []
    for p in PRODUCTS:
        if p['price'] > budget: continue
        features = {**p, 'firmness': max(0, 10 - abs(p['firmness'] - firmness)*2)}
        if position == 'side' and p['firmness'] >= 8: features['pressure'] = max(0,p['pressure']-2)
        score = round(sum(features[k]*w for k,w in weights.items())*10, 2)
        ranked.append({**p,'score':score,'source':f'demo-catalog:{p["id"]}'})
    return sorted(ranked, key=lambda x:(-x['score'],x['price'],x['id']))
