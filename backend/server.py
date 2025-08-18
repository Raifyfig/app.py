from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import json
import asyncio
import numpy as np
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timezone
import pytz
from collections import deque
import aiohttp

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Brazil/São Paulo timezone
SP_TZ = pytz.timezone('America/Sao_Paulo')

def get_sp_time():
    """Get current time in São Paulo timezone"""
    return datetime.now(SP_TZ)
market_data = {
    'BTCUSDT': deque(maxlen=200),
    'ETHUSDT': deque(maxlen=200)
}

active_connections = []

# Pydantic Models
class CandleData(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    timestamp: datetime
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: float

class TrendSignal(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    timestamp: datetime
    signal_type: str  # 'STRONG_BUY', 'STRONG_SELL'
    confidence: float
    price: float
    indicators: Dict
    
class MarketAnalysis(BaseModel):
    symbol: str
    current_price: float
    trend_signal: Optional[str]
    confidence: float
    rsi: float
    macd: float
    ema_12: float
    ema_26: float
    volume_analysis: str
    timestamp: datetime

# Technical Analysis Functions
def calculate_ema(prices, period):
    """Calculate Exponential Moving Average"""
    if len(prices) < period:
        return None
    prices_array = np.array(prices)
    alpha = 2 / (period + 1)
    ema = prices_array[0]
    for price in prices_array[1:]:
        ema = (price * alpha) + (ema * (1 - alpha))
    return ema

def calculate_rsi(prices, period=14):
    """Calculate Relative Strength Index"""
    if len(prices) < period + 1:
        return 50
    
    prices_array = np.array(prices)
    deltas = np.diff(prices_array)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    
    avg_gain = np.mean(gains[-period:])
    avg_loss = np.mean(losses[-period:])
    
    if avg_loss == 0:
        return 100
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_macd(prices, fast=12, slow=26, signal=9):
    """Calculate MACD"""
    if len(prices) < slow:
        return 0, 0
    
    ema_fast = calculate_ema(prices, fast)
    ema_slow = calculate_ema(prices, slow)
    
    if ema_fast is None or ema_slow is None:
        return 0, 0
    
    macd_line = ema_fast - ema_slow
    return macd_line, 0  # Simplified, not calculating signal line

def analyze_volume(volumes, prices):
    """Analyze volume patterns"""
    if len(volumes) < 10:
        return "NORMAL"
    
    recent_volume = np.mean(volumes[-5:])
    avg_volume = np.mean(volumes[-20:])
    
    if recent_volume > avg_volume * 1.5:
        return "HIGH"
    elif recent_volume < avg_volume * 0.7:
        return "LOW"
    return "NORMAL"

def detect_strong_trend(candles):
    """Detect strong trends using multiple indicators"""
    if len(candles) < 50:
        return None
    
    prices = [float(c['close']) for c in candles]
    volumes = [float(c['volume']) for c in candles]
    
    # Calculate indicators
    rsi = calculate_rsi(prices)
    macd_line, _ = calculate_macd(prices)
    ema_12 = calculate_ema(prices, 12)
    ema_26 = calculate_ema(prices, 26)
    volume_trend = analyze_volume(volumes, prices)
    
    # Current price and price momentum
    current_price = prices[-1]
    price_change = (prices[-1] - prices[-10]) / prices[-10] * 100
    short_momentum = (prices[-1] - prices[-5]) / prices[-5] * 100
    
    confidence = 0
    signal = None
    
    # Enhanced Strong Buy Conditions
    buy_conditions = 0
    buy_score = 0
    
    # RSI conditions
    if 20 <= rsi <= 40:  # Oversold but recovering
        buy_conditions += 1
        buy_score += 15
    elif 40 <= rsi <= 60:  # Neutral with upward momentum
        if short_momentum > 0:
            buy_conditions += 1
            buy_score += 10
    
    # MACD conditions
    if macd_line > 0 and ema_12 > ema_26:
        buy_conditions += 1
        buy_score += 20
    
    # Price momentum conditions
    if price_change > 2:
        buy_conditions += 1
        buy_score += 15
    if short_momentum > 1:
        buy_conditions += 1
        buy_score += 10
    
    # Volume conditions
    if volume_trend == "HIGH":
        buy_conditions += 1
        buy_score += 15
    
    # Enhanced Strong Sell Conditions
    sell_conditions = 0
    sell_score = 0
    
    # RSI conditions
    if 60 <= rsi <= 80:  # Overbought
        sell_conditions += 1
        sell_score += 15
    elif rsi > 80:  # Very overbought
        sell_conditions += 1
        sell_score += 25
    
    # MACD conditions
    if macd_line < 0 and ema_12 < ema_26:
        sell_conditions += 1
        sell_score += 20
    
    # Price momentum conditions
    if price_change < -2:
        sell_conditions += 1
        sell_score += 15
    if short_momentum < -1:
        sell_conditions += 1
        sell_score += 10
    
    # Volume conditions
    if volume_trend == "HIGH":
        sell_conditions += 1
        sell_score += 15
    
    # Determine signal strength with enhanced scoring
    if buy_conditions >= 3 and buy_score >= 50:
        signal = "STRONG_BUY"
        confidence = min(buy_score, 95)
    elif sell_conditions >= 3 and sell_score >= 50:
        signal = "STRONG_SELL"
        confidence = min(sell_score, 95)
    
    # Always return analysis data, even if no strong signal
    return {
        'signal': signal,
        'confidence': confidence,
        'rsi': rsi,
        'macd': macd_line,
        'ema_12': ema_12,
        'ema_26': ema_26,
        'volume_analysis': volume_trend,
        'price_change': price_change,
        'short_momentum': short_momentum,
        'buy_score': buy_score,
        'sell_score': sell_score
    }

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections.copy():
            try:
                await connection.send_text(json.dumps(message))
            except:
                self.disconnect(connection)

manager = ConnectionManager()

# Alternative data sources (when Binance is blocked)
async def fetch_alternative_crypto_data():
    """Fetch real-time data from CryptoCompare API"""
    symbols = {'BTCUSDT': 'BTC', 'ETHUSDT': 'ETH'}
    
    for binance_symbol, crypto_symbol in symbols.items():
        try:
            # CryptoCompare API - FREE and reliable
            url = f"https://min-api.cryptocompare.com/data/v2/histominute?fsym={crypto_symbol}&tsym=USD&limit=100"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        if data['Response'] == 'Success':
                            candles_data = data['Data']['Data']
                            
                            # Process historical minute data
                            for candle_data in candles_data:
                                candle = {
                                    'timestamp': candle_data['time'] * 1000,  # Convert to milliseconds
                                    'open': float(candle_data['open']),
                                    'high': float(candle_data['high']),
                                    'low': float(candle_data['low']),
                                    'close': float(candle_data['close']),
                                    'volume': float(candle_data['volumeto'])  # Volume in USD
                                }
                                
                                # Add to market data (avoid duplicates)
                                existing_timestamps = {c['timestamp'] for c in market_data[binance_symbol]}
                                if candle['timestamp'] not in existing_timestamps:
                                    market_data[binance_symbol].append(candle)
                            
                            logger.info(f"Fetched {len(candles_data)} real candles for {binance_symbol} from CryptoCompare")
                            return True  # Successfully fetched real data
                            
                    else:
                        logger.warning(f"CryptoCompare API returned status {response.status} for {crypto_symbol}")
                        
        except Exception as e:
            logger.warning(f"Could not fetch from CryptoCompare for {crypto_symbol}: {e}")
    
    return False  # Failed to fetch real data
async def generate_simulated_data():
    """Generate realistic crypto market data for demo purposes"""
    import random
    import time
    
    symbols = ['BTCUSDT', 'ETHUSDT']
    base_prices = {'BTCUSDT': 60000, 'ETHUSDT': 3200}
    
    for symbol in symbols:
        try:
            base_price = base_prices[symbol]
            current_time = int(time.time() * 1000)
            
            # Generate 100 realistic candles
            candles = []
            price = base_price
            
            for i in range(100):
                # Simulate realistic price movement
                volatility = 0.002 if symbol == 'BTCUSDT' else 0.003  # ETH more volatile
                
                # Random walk with occasional strong moves
                change = random.normalvariate(0, volatility)
                
                # Add trend bias occasionally (simulate strong trends)
                if random.random() < 0.05:  # 5% chance of strong move
                    trend_strength = random.choice([1, -1]) * random.uniform(0.01, 0.03)
                    change += trend_strength
                
                # Calculate OHLC
                open_price = price
                close_price = price * (1 + change)
                
                # Generate realistic high/low
                high_low_range = abs(change) + random.uniform(0.001, 0.005)
                high_price = max(open_price, close_price) * (1 + high_low_range/2)
                low_price = min(open_price, close_price) * (1 - high_low_range/2)
                
                # Generate realistic volume
                volume = random.uniform(100, 1000)
                if abs(change) > 0.01:  # Higher volume on big moves
                    volume *= random.uniform(2, 5)
                
                candle = {
                    'timestamp': current_time - (99-i) * 60000,  # 1 minute intervals
                    'open': round(open_price, 2),
                    'high': round(high_price, 2),
                    'low': round(low_price, 2),
                    'close': round(close_price, 2),
                    'volume': round(volume, 2)
                }
                
                candles.append(candle)
                price = close_price
            
            # Clear existing data and add new simulated data
            market_data[symbol].clear()
            for candle in candles:
                market_data[symbol].append(candle)
            
            logger.info(f"Generated {len(candles)} simulated candles for {symbol}")
            
            # Analyze the simulated data
            if len(market_data[symbol]) > 50:
                analysis = detect_strong_trend(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi'] if analysis else 50,
                    macd=analysis['macd'] if analysis else 0,
                    ema_12=analysis['ema_12'] if analysis else latest_candle['close'],
                    ema_26=analysis['ema_26'] if analysis else latest_candle['close'],
                    volume_analysis=analysis['volume_analysis'] if analysis else 'NORMAL',
                    timestamp=get_sp_time()
                )
                
                # Broadcast to connected clients
                await manager.broadcast({
                    'type': 'market_update',
                    'data': market_analysis.dict()
                })
                
                # Store strong signals in database
                if analysis and analysis['confidence'] >= 70:
                    signal = TrendSignal(
                        symbol=symbol,
                        timestamp=datetime.now(timezone.utc),
                        signal_type=analysis['signal'],
                        confidence=analysis['confidence'],
                        price=latest_candle['close'],
                        indicators=analysis
                    )
                    await db.trend_signals.insert_one(signal.dict())
                    
                    # Broadcast strong signal
                    await manager.broadcast({
                        'type': 'strong_signal',
                        'data': signal.dict()
                    })
                    
                    logger.info(f"Strong signal detected: {symbol} - {analysis['signal']} - {analysis['confidence']:.1f}%")
                    
        except Exception as e:
            logger.error(f"Error generating simulated data for {symbol}: {e}")

# Binance API handler with multiple fallbacks
async def fetch_binance_data():
    """Fetch data from Binance REST API with multiple fallbacks"""
    
    # Try 1: Binance API
    binance_success = await try_binance_api()
    if binance_success:
        logger.info("Using real Binance data")
        await process_market_data()
        return
    
    # Try 2: CryptoCompare API (REAL DATA)
    crypto_compare_success = await fetch_alternative_crypto_data()
    if crypto_compare_success:
        logger.info("Using real CryptoCompare data")
        await process_market_data()
        return
    
    # Try 3: Simulated data (last resort)
    logger.info("All real APIs failed, using simulated data for demonstration")
    await generate_simulated_data()

async def try_binance_api():
    """Try to fetch from Binance API"""
    symbols = ['BTCUSDT', 'ETHUSDT']
    success_count = 0
    
    for symbol in symbols:
        try:
            url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval=1m&limit=100"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        klines = await response.json()
                        
                        # Process klines data
                        for kline in klines:
                            candle = {
                                'timestamp': kline[0],
                                'open': float(kline[1]),
                                'high': float(kline[2]),
                                'low': float(kline[3]),
                                'close': float(kline[4]),
                                'volume': float(kline[5])
                            }
                            
                            # Add to market data (avoid duplicates)
                            existing_timestamps = {c['timestamp'] for c in market_data[symbol]}
                            if candle['timestamp'] not in existing_timestamps:
                                market_data[symbol].append(candle)
                        
                        success_count += 1
                        logger.info(f"Fetched {len(klines)} candles for {symbol} from Binance")
                        
        except Exception as e:
            logger.warning(f"Binance API failed for {symbol}: {e}")
    
    return success_count > 0

async def process_market_data():
    """Process market data and broadcast updates"""
    # Process market data and broadcast updates
    symbols = ['BTCUSDT', 'ETHUSDT']
    
    for symbol in symbols:
        try:
            if len(market_data[symbol]) > 50:
                analysis = detect_strong_trend(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi'] if analysis else 50,
                    macd=analysis['macd'] if analysis else 0,
                    ema_12=analysis['ema_12'] if analysis else latest_candle['close'],
                    ema_26=analysis['ema_26'] if analysis else latest_candle['close'],
                    volume_analysis=analysis['volume_analysis'] if analysis else 'NORMAL',
                    timestamp=get_sp_time()
                )
                
                # Broadcast to connected clients
                await manager.broadcast({
                    'type': 'market_update',
                    'data': market_analysis.dict()
                })
                
                # Store strong signals in database
                if analysis and analysis['confidence'] >= 70 and analysis['signal']:
                    signal = TrendSignal(
                        symbol=symbol,
                        timestamp=get_sp_time(),
                        signal_type=analysis['signal'],
                        confidence=analysis['confidence'],
                        price=latest_candle['close'],
                        indicators=analysis
                    )
                    await db.trend_signals.insert_one(signal.dict())
                    
                    # Broadcast strong signal
                    await manager.broadcast({
                        'type': 'strong_signal',
                        'data': signal.dict()
                    })
                    
                    logger.info(f"🚨 STRONG SIGNAL: {symbol} - {analysis['signal']} - {analysis['confidence']:.1f}%")
                    
        except Exception as e:
            logger.error(f"Error processing data for {symbol}: {e}")
    symbols = ['BTCUSDT', 'ETHUSDT']
    
    # Try Binance API first
    binance_success = False
    
    for symbol in symbols:
        try:
            # Get recent klines from Binance API
            url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval=1m&limit=100"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        klines = await response.json()
                        
                        # Process klines data
                        for kline in klines:
                            candle = {
                                'timestamp': kline[0],
                                'open': float(kline[1]),
                                'high': float(kline[2]),
                                'low': float(kline[3]),
                                'close': float(kline[4]),
                                'volume': float(kline[5])
                            }
                            
                            # Add to market data (avoid duplicates)
                            existing_timestamps = {c['timestamp'] for c in market_data[symbol]}
                            if candle['timestamp'] not in existing_timestamps:
                                market_data[symbol].append(candle)
                        
                        logger.info(f"Fetched {len(klines)} candles for {symbol} from Binance")
                        binance_success = True
                        
                    else:
                        logger.warning(f"Binance API returned status {response.status} for {symbol}")
                        
        except Exception as e:
            logger.warning(f"Could not fetch from Binance for {symbol}: {e}")
    
    # If Binance failed, use simulated data
    if not binance_success:
        logger.info("Binance not accessible, using simulated data for demonstration")
        await generate_simulated_data()
        return
    
    # Process real Binance data
    for symbol in symbols:
        try:
            if len(market_data[symbol]) > 50:
                analysis = detect_strong_trend(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi'] if analysis else 50,
                    macd=analysis['macd'] if analysis else 0,
                    ema_12=analysis['ema_12'] if analysis else latest_candle['close'],
                    ema_26=analysis['ema_26'] if analysis else latest_candle['close'],
                    volume_analysis=analysis['volume_analysis'] if analysis else 'NORMAL',
                    timestamp=get_sp_time()
                )
                
                # Broadcast to connected clients
                await manager.broadcast({
                    'type': 'market_update',
                    'data': market_analysis.dict()
                })
                
                # Store strong signals in database
                if analysis and analysis['confidence'] >= 70:
                    signal = TrendSignal(
                        symbol=symbol,
                        timestamp=datetime.now(timezone.utc),
                        signal_type=analysis['signal'],
                        confidence=analysis['confidence'],
                        price=latest_candle['close'],
                        indicators=analysis
                    )
                    await db.trend_signals.insert_one(signal.dict())
                    
                    # Broadcast strong signal
                    await manager.broadcast({
                        'type': 'strong_signal',
                        'data': signal.dict()
                    })
                    
                    logger.info(f"Strong signal detected: {symbol} - {analysis['signal']} - {analysis['confidence']:.1f}%")
                    
        except Exception as e:
            logger.error(f"Error processing data for {symbol}: {e}")

# Periodic data fetcher
async def periodic_data_fetcher():
    """Periodically fetch data from Binance"""
    while True:
        try:
            await fetch_binance_data()
            await asyncio.sleep(30)  # Fetch every 30 seconds
        except Exception as e:
            logger.error(f"Error in periodic fetcher: {e}")
            await asyncio.sleep(30)

# API Routes
@api_router.get("/")
async def root():
    return {"message": "Crypto Trend Analyzer API"}

@api_router.get("/market-data/{symbol}")
async def get_market_data(symbol: str):
    """Get current market data for a symbol"""
    if symbol.upper() in market_data and market_data[symbol.upper()]:
        latest_candle = market_data[symbol.upper()][-1]
        analysis = detect_strong_trend(list(market_data[symbol.upper()]))
        
        return {
            'symbol': symbol.upper(),
            'current_price': latest_candle['close'],
            'analysis': analysis,  # This will always have data now
            'candle_data': latest_candle,
            'timestamp': get_sp_time().isoformat()
        }
    return {'error': 'No data available for this symbol'}

@api_router.delete("/signals/clear")
async def clear_signals():
    """Clear all signals from database"""
    result = await db.trend_signals.delete_many({})
    return {"message": f"Cleared {result.deleted_count} signals"}

@api_router.get("/signals", response_model=List[TrendSignal])
async def get_recent_signals():
    """Get recent strong trend signals"""
    signals = await db.trend_signals.find().sort("timestamp", -1).limit(50).to_list(50)
    return [TrendSignal(**signal) for signal in signals]

@api_router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_event():
    """Start Binance data fetcher"""
    asyncio.create_task(periodic_data_fetcher())

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()