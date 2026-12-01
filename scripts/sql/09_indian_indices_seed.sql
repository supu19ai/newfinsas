-- Indian Market Indices Seed
-- asset_class = 'IX', country_code = 'IN'
-- UII format: IX.IN.{SYMBOL}

INSERT INTO platform.asset_registry
    (uii, name, asset_class, country_code, exchange, currency, primary_sector, sub_industry, is_active)
VALUES
    -- ── NSE BROAD MARKET ─────────────────────────────────────────────────────
    ('IX.IN.NIFTY50',        'NIFTY 50',                      'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.NIFTYNXT50',     'NIFTY Next 50',                 'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.NIFTY100',       'NIFTY 100',                     'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.NIFTY200',       'NIFTY 200',                     'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.NIFTY500',       'NIFTY 500',                     'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.NIFTYTOTAL',     'NIFTY Total Market',            'IX', 'IN', 'NSE', 'INR', 'Index', 'Broad Market', TRUE),

    -- ── NSE MID & SMALL CAP ──────────────────────────────────────────────────
    ('IX.IN.NIFTYMID50',     'NIFTY Midcap 50',               'IX', 'IN', 'NSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.NIFTYMID100',    'NIFTY Midcap 100',              'IX', 'IN', 'NSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.NIFTYMID150',    'NIFTY Midcap 150',              'IX', 'IN', 'NSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.NIFTYMIDSEL',    'NIFTY Midcap Select',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.NIFTYSML50',     'NIFTY Smallcap 50',             'IX', 'IN', 'NSE', 'INR', 'Index', 'Small Cap',    TRUE),
    ('IX.IN.NIFTYSML100',    'NIFTY Smallcap 100',            'IX', 'IN', 'NSE', 'INR', 'Index', 'Small Cap',    TRUE),
    ('IX.IN.NIFTYSML250',    'NIFTY Smallcap 250',            'IX', 'IN', 'NSE', 'INR', 'Index', 'Small Cap',    TRUE),
    ('IX.IN.NIFTYMICRO250',  'NIFTY Microcap 250',            'IX', 'IN', 'NSE', 'INR', 'Index', 'Micro Cap',    TRUE),
    ('IX.IN.NIFTYLMCAP250',  'NIFTY LargeMidcap 250',         'IX', 'IN', 'NSE', 'INR', 'Index', 'Multi Cap',    TRUE),
    ('IX.IN.NIFTYMSML400',   'NIFTY MidSmallcap 400',         'IX', 'IN', 'NSE', 'INR', 'Index', 'Multi Cap',    TRUE),

    -- ── NSE SECTORAL ─────────────────────────────────────────────────────────
    ('IX.IN.NIFTYAUTO',      'NIFTY Auto',                    'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYBANK',      'NIFTY Bank',                    'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYCONDUR',    'NIFTY Consumer Durables',       'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYFIN',       'NIFTY Financial Services',      'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYFIN2550',   'NIFTY Financial Services 25/50','IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYFINXBK',    'NIFTY Fin Services Ex-Bank',    'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYFMCG',      'NIFTY FMCG',                   'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYHC',        'NIFTY Healthcare',              'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYIT',        'NIFTY IT',                      'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYMEDIA',     'NIFTY Media',                   'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYMETAL',     'NIFTY Metal',                   'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYOG',        'NIFTY Oil & Gas',               'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYPHARMA',    'NIFTY Pharma',                  'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYPSUBANK',   'NIFTY PSU Bank',                'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYREALTY',    'NIFTY Realty',                  'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.NIFTYPRIVBANK',  'NIFTY Private Bank',            'IX', 'IN', 'NSE', 'INR', 'Index', 'Sectoral',     TRUE),

    -- ── NSE THEMATIC ─────────────────────────────────────────────────────────
    ('IX.IN.NIFTYINFRA',     'NIFTY Infrastructure',          'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYCPSE',      'NIFTY CPSE',                    'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYDEFENCE',   'NIFTY India Defence',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYDIGITAL',   'NIFTY India Digital',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYMFG',       'NIFTY India Manufacturing',     'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYTOURISM',   'NIFTY India Tourism',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYMOBILITY',  'NIFTY Mobility',                'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),
    ('IX.IN.NIFTYENERGY',    'NIFTY Energy',                  'IX', 'IN', 'NSE', 'INR', 'Index', 'Thematic',     TRUE),

    -- ── NSE STRATEGY / FACTOR ─────────────────────────────────────────────────
    ('IX.IN.NIFTYDIV50',     'NIFTY Dividend Opportunities 50','IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',    TRUE),
    ('IX.IN.NIFTYQ30',       'NIFTY100 Quality 30',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),
    ('IX.IN.NIFTYV20',       'NIFTY50 Value 20',              'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),
    ('IX.IN.NIFTYALPHA50',   'NIFTY Alpha 50',                'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),
    ('IX.IN.NIFTYQ200',      'NIFTY200 Quality 30',           'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),
    ('IX.IN.NIFTYLOWVOL',    'NIFTY100 Low Volatility 30',    'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),
    ('IX.IN.NIFTYMOM30',     'NIFTY200 Momentum 30',          'IX', 'IN', 'NSE', 'INR', 'Index', 'Strategy',     TRUE),

    -- ── BSE BROAD MARKET ──────────────────────────────────────────────────────
    ('IX.IN.SENSEX',         'BSE SENSEX',                    'IX', 'IN', 'BSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.SENSEX50',       'BSE SENSEX 50',                 'IX', 'IN', 'BSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.BSE100',         'BSE 100',                       'IX', 'IN', 'BSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.BSE200',         'BSE 200',                       'IX', 'IN', 'BSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.BSE500',         'BSE 500',                       'IX', 'IN', 'BSE', 'INR', 'Index', 'Broad Market', TRUE),
    ('IX.IN.BSEMIDCAP',      'BSE MidCap',                    'IX', 'IN', 'BSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.BSEMIDSEL',      'BSE MidCap Select',             'IX', 'IN', 'BSE', 'INR', 'Index', 'Mid Cap',      TRUE),
    ('IX.IN.BSESMLCAP',      'BSE SmallCap',                  'IX', 'IN', 'BSE', 'INR', 'Index', 'Small Cap',    TRUE),
    ('IX.IN.BSESMLSEL',      'BSE SmallCap Select',           'IX', 'IN', 'BSE', 'INR', 'Index', 'Small Cap',    TRUE),
    ('IX.IN.BSELARGECAP',    'BSE LargeCap',                  'IX', 'IN', 'BSE', 'INR', 'Index', 'Large Cap',    TRUE),

    -- ── BSE SECTORAL ──────────────────────────────────────────────────────────
    ('IX.IN.BANKEX',         'BSE BANKEX',                    'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEAUTO',        'BSE Auto',                      'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSECAPGDS',      'BSE Capital Goods',             'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSECONDUR',      'BSE Consumer Durables',         'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEENERGY',      'BSE Energy',                    'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEFIN',         'BSE Finance',                   'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEFMCG',        'BSE FMCG',                      'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEHC',          'BSE Healthcare',                'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEIT',          'BSE IT',                        'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEMETAL',       'BSE Metal',                     'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEOG',          'BSE Oil & Gas',                 'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEPOWER',       'BSE Power',                     'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEREALTY',      'BSE Realty',                    'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSETECK',        'BSE Teck',                      'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSETELECOM',     'BSE Telecom',                   'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSEINDUSTRIALS', 'BSE Industrials',               'IX', 'IN', 'BSE', 'INR', 'Index', 'Sectoral',     TRUE),
    ('IX.IN.BSECPSE',        'BSE CPSE',                      'IX', 'IN', 'BSE', 'INR', 'Index', 'Thematic',     TRUE)

ON CONFLICT (uii) DO UPDATE SET
    name           = EXCLUDED.name,
    primary_sector = EXCLUDED.primary_sector,
    sub_industry   = EXCLUDED.sub_industry,
    updated_at     = NOW();

-- ── Metadata: yfinance tickers (confirmed working) ──────────────────────────
INSERT INTO platform.metadata (uii, key, value)
VALUES
    -- NSE broad
    ('IX.IN.NIFTY50',     'yfinance_ticker', '^NSEI'),
    ('IX.IN.NIFTYNXT50',  'yfinance_ticker', '^NSENXT50'),
    ('IX.IN.NIFTY100',    'yfinance_ticker', '^CNX100'),
    ('IX.IN.NIFTY500',    'yfinance_ticker', '^CRSLDX'),
    -- NSE sectoral (confirmed)
    ('IX.IN.NIFTYAUTO',   'yfinance_ticker', '^CNXAUTO'),
    ('IX.IN.NIFTYBANK',   'yfinance_ticker', '^NSEBANK'),
    ('IX.IN.NIFTYFIN',    'yfinance_ticker', '^CNXFINANCE'),
    ('IX.IN.NIFTYFMCG',   'yfinance_ticker', '^CNXFMCG'),
    ('IX.IN.NIFTYIT',     'yfinance_ticker', '^CNXIT'),
    ('IX.IN.NIFTYMEDIA',  'yfinance_ticker', '^CNXMEDIA'),
    ('IX.IN.NIFTYMETAL',  'yfinance_ticker', '^CNXMETAL'),
    ('IX.IN.NIFTYOG',     'yfinance_ticker', '^CNXENERGY'),
    ('IX.IN.NIFTYPHARMA', 'yfinance_ticker', '^CNXPHARMA'),
    ('IX.IN.NIFTYPSUBANK','yfinance_ticker', '^CNXPSUBANK'),
    ('IX.IN.NIFTYREALTY', 'yfinance_ticker', '^CNXREALTY'),
    -- NSE mid/small
    ('IX.IN.NIFTYMID100', 'yfinance_ticker', '^CNXMIDCAP'),
    ('IX.IN.NIFTYSML100', 'yfinance_ticker', '^CNXSMALLCAP'),
    -- BSE
    ('IX.IN.SENSEX',      'yfinance_ticker', '^BSESN')

ON CONFLICT (uii, key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW();

-- ── Metadata: NSE symbol codes ───────────────────────────────────────────────
INSERT INTO platform.metadata (uii, key, value)
VALUES
    ('IX.IN.NIFTY50',        'nse_symbol', 'NIFTY 50'),
    ('IX.IN.NIFTYNXT50',     'nse_symbol', 'NIFTY NEXT 50'),
    ('IX.IN.NIFTY100',       'nse_symbol', 'NIFTY 100'),
    ('IX.IN.NIFTY200',       'nse_symbol', 'NIFTY 200'),
    ('IX.IN.NIFTY500',       'nse_symbol', 'NIFTY 500'),
    ('IX.IN.NIFTYTOTAL',     'nse_symbol', 'NIFTY TOTAL MARKET'),
    ('IX.IN.NIFTYMID50',     'nse_symbol', 'NIFTY MIDCAP 50'),
    ('IX.IN.NIFTYMID100',    'nse_symbol', 'NIFTY MIDCAP 100'),
    ('IX.IN.NIFTYMID150',    'nse_symbol', 'NIFTY MIDCAP 150'),
    ('IX.IN.NIFTYMIDSEL',    'nse_symbol', 'NIFTY MIDCAP SELECT'),
    ('IX.IN.NIFTYSML50',     'nse_symbol', 'NIFTY SMALLCAP 50'),
    ('IX.IN.NIFTYSML100',    'nse_symbol', 'NIFTY SMALLCAP 100'),
    ('IX.IN.NIFTYSML250',    'nse_symbol', 'NIFTY SMALLCAP 250'),
    ('IX.IN.NIFTYMICRO250',  'nse_symbol', 'NIFTY MICROCAP 250'),
    ('IX.IN.NIFTYLMCAP250',  'nse_symbol', 'NIFTY LARGEMIDCAP 250'),
    ('IX.IN.NIFTYMSML400',   'nse_symbol', 'NIFTY MIDSMALLCAP 400'),
    ('IX.IN.NIFTYAUTO',      'nse_symbol', 'NIFTY AUTO'),
    ('IX.IN.NIFTYBANK',      'nse_symbol', 'NIFTY BANK'),
    ('IX.IN.NIFTYCONDUR',    'nse_symbol', 'NIFTY CONSUMER DURABLES'),
    ('IX.IN.NIFTYFIN',       'nse_symbol', 'NIFTY FINANCIAL SERVICES'),
    ('IX.IN.NIFTYFIN2550',   'nse_symbol', 'NIFTY FIN SERVICE 25/50'),
    ('IX.IN.NIFTYFINXBK',    'nse_symbol', 'NIFTY FIN SERVICES EX-BANK'),
    ('IX.IN.NIFTYFMCG',      'nse_symbol', 'NIFTY FMCG'),
    ('IX.IN.NIFTYHC',        'nse_symbol', 'NIFTY HEALTHCARE INDEX'),
    ('IX.IN.NIFTYIT',        'nse_symbol', 'NIFTY IT'),
    ('IX.IN.NIFTYMEDIA',     'nse_symbol', 'NIFTY MEDIA'),
    ('IX.IN.NIFTYMETAL',     'nse_symbol', 'NIFTY METAL'),
    ('IX.IN.NIFTYOG',        'nse_symbol', 'NIFTY OIL & GAS'),
    ('IX.IN.NIFTYPHARMA',    'nse_symbol', 'NIFTY PHARMA'),
    ('IX.IN.NIFTYPSUBANK',   'nse_symbol', 'NIFTY PSU BANK'),
    ('IX.IN.NIFTYREALTY',    'nse_symbol', 'NIFTY REALTY'),
    ('IX.IN.NIFTYPRIVBANK',  'nse_symbol', 'NIFTY PRIVATE BANK'),
    ('IX.IN.NIFTYINFRA',     'nse_symbol', 'NIFTY INFRASTRUCTURE'),
    ('IX.IN.NIFTYCPSE',      'nse_symbol', 'NIFTY CPSE'),
    ('IX.IN.NIFTYDEFENCE',   'nse_symbol', 'NIFTY INDIA DEFENCE'),
    ('IX.IN.NIFTYDIGITAL',   'nse_symbol', 'NIFTY INDIA DIGITAL'),
    ('IX.IN.NIFTYMFG',       'nse_symbol', 'NIFTY INDIA MANUFACTURING'),
    ('IX.IN.NIFTYTOURISM',   'nse_symbol', 'NIFTY INDIA TOURISM'),
    ('IX.IN.NIFTYMOBILITY',  'nse_symbol', 'NIFTY MOBILITY'),
    ('IX.IN.NIFTYENERGY',    'nse_symbol', 'NIFTY ENERGY'),
    ('IX.IN.NIFTYDIV50',     'nse_symbol', 'NIFTY DIVIDEND OPPORTUNITIES 50'),
    ('IX.IN.NIFTYQ30',       'nse_symbol', 'NIFTY100 QUALITY 30'),
    ('IX.IN.NIFTYV20',       'nse_symbol', 'NIFTY50 VALUE 20'),
    ('IX.IN.NIFTYALPHA50',   'nse_symbol', 'NIFTY ALPHA 50'),
    ('IX.IN.NIFTYQ200',      'nse_symbol', 'NIFTY200 QUALITY 30'),
    ('IX.IN.NIFTYLOWVOL',    'nse_symbol', 'NIFTY100 LOW VOLATILITY 30'),
    ('IX.IN.NIFTYMOM30',     'nse_symbol', 'NIFTY200 MOMENTUM 30'),
    ('IX.IN.SENSEX',         'bse_symbol', 'SENSEX'),
    ('IX.IN.SENSEX50',       'bse_symbol', 'SENSEX50'),
    ('IX.IN.BSE100',         'bse_symbol', 'BSE100'),
    ('IX.IN.BSE200',         'bse_symbol', 'BSE200'),
    ('IX.IN.BSE500',         'bse_symbol', 'BSE500'),
    ('IX.IN.BSEMIDCAP',      'bse_symbol', 'BSEMIDCAP'),
    ('IX.IN.BSEMIDSEL',      'bse_symbol', 'BSEMIDSELECT'),
    ('IX.IN.BSESMLCAP',      'bse_symbol', 'BSESMALLCAP'),
    ('IX.IN.BSESMLSEL',      'bse_symbol', 'BSESMALLSELECT'),
    ('IX.IN.BSELARGECAP',    'bse_symbol', 'BSELARGECAP'),
    ('IX.IN.BANKEX',         'bse_symbol', 'BANKEX'),
    ('IX.IN.BSEAUTO',        'bse_symbol', 'AUTO'),
    ('IX.IN.BSECAPGDS',      'bse_symbol', 'CAPG'),
    ('IX.IN.BSECONDUR',      'bse_symbol', 'CONSDUR'),
    ('IX.IN.BSEENERGY',      'bse_symbol', 'ENERGY'),
    ('IX.IN.BSEFIN',         'bse_symbol', 'FINANCE'),
    ('IX.IN.BSEFMCG',        'bse_symbol', 'FMCG'),
    ('IX.IN.BSEHC',          'bse_symbol', 'HEALTHCARE'),
    ('IX.IN.BSEIT',          'bse_symbol', 'IT'),
    ('IX.IN.BSEMETAL',       'bse_symbol', 'METAL'),
    ('IX.IN.BSEOG',          'bse_symbol', 'OILGAS'),
    ('IX.IN.BSEPOWER',       'bse_symbol', 'POWER'),
    ('IX.IN.BSEREALTY',      'bse_symbol', 'REALTY'),
    ('IX.IN.BSETECK',        'bse_symbol', 'TECK'),
    ('IX.IN.BSETELECOM',     'bse_symbol', 'TELECOM'),
    ('IX.IN.BSEINDUSTRIALS', 'bse_symbol', 'INDUSTRIALS'),
    ('IX.IN.BSECPSE',        'bse_symbol', 'CPSE')

ON CONFLICT (uii, key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW();
