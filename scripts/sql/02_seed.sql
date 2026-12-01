-- Task 1.2: Seed test instruments into asset_registry
-- Covers all asset classes used in the platform (EQ, CR, FO)

INSERT INTO platform.asset_registry
    (uii, name, asset_class, country_code, exchange, currency, primary_sector, sub_industry, parent_index, sector_weight)
VALUES
    -- US Equities
    ('EQ.US.AAPL',  'Apple Inc.',               'EQ', 'US', 'NASDAQ', 'USD', 'Technology',    'Consumer Electronics',       'SP500',  0.070),
    ('EQ.US.MSFT',  'Microsoft Corporation',    'EQ', 'US', 'NASDAQ', 'USD', 'Technology',    'Software Infrastructure',    'SP500',  0.065),
    ('EQ.US.TSLA',  'Tesla Inc.',               'EQ', 'US', 'NASDAQ', 'USD', 'Consumer Disc', 'Electric Vehicles',          'SP500',  0.020),

    -- Indian Equities
    ('EQ.IN.SBIN',  'State Bank of India',      'EQ', 'IN', 'NSE',    'INR', 'Financials',    'Diversified Banks',          'NIFTY50',0.030),
    ('EQ.IN.RELIANCE','Reliance Industries',    'EQ', 'IN', 'NSE',    'INR', 'Energy',        'Integrated Oil & Gas',       'NIFTY50',0.095),
    ('EQ.IN.INFY',  'Infosys Limited',          'EQ', 'IN', 'NSE',    'INR', 'Technology',    'IT Services',                'NIFTY50',0.055),

    -- Crypto (cross-listed, no exchange/index)
    ('CR.XX.BTC',   'Bitcoin',                  'CR', 'XX', NULL,     'USD', 'Crypto',        'Proof-of-Work',              NULL,     NULL),
    ('CR.XX.ETH',   'Ethereum',                 'CR', 'XX', NULL,     'USD', 'Crypto',        'Smart Contract Platform',    NULL,     NULL),

    -- Indian Futures/Options (sample contract, expires 2026-11-27)
    ('FO.IN.NIFTY26NOV26000CE', 'NIFTY 26000 CE Nov 2026', 'FO', 'IN', 'NSE', 'INR', 'Derivatives', 'Index Options', 'NIFTY50', NULL)

ON CONFLICT (uii) DO NOTHING;

-- Seed metadata for data vendor symbol mappings
INSERT INTO platform.metadata (uii, key, value) VALUES
    ('EQ.US.AAPL', 'yfinance_ticker', 'AAPL'),
    ('EQ.US.MSFT', 'yfinance_ticker', 'MSFT'),
    ('EQ.US.TSLA', 'yfinance_ticker', 'TSLA'),
    ('EQ.IN.SBIN', 'yfinance_ticker', 'SBIN.NS'),
    ('EQ.IN.RELIANCE', 'yfinance_ticker', 'RELIANCE.NS'),
    ('EQ.IN.INFY', 'yfinance_ticker', 'INFY.NS'),
    ('CR.XX.BTC',  'yfinance_ticker', 'BTC-USD'),
    ('CR.XX.ETH',  'yfinance_ticker', 'ETH-USD')
ON CONFLICT (uii, key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW();
