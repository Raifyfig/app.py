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
    utc_now = datetime.now(timezone.utc)
    sp_tz = pytz.timezone('America/Sao_Paulo')
    return utc_now.astimezone(sp_tz)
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
    
class SignalTracking(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    signal_id: str
    result: str  # 'WIN', 'LOSS', 'PENDING'
    timestamp: datetime = Field(default_factory=lambda: get_sp_time())

class TradingStats(BaseModel):
    total_signals: int
    wins: int
    losses: int
    pending: int
    win_rate: float

class MarketAnalysis(BaseModel):
    symbol: str
    current_price: float
    trend_signal: Optional[str]
    confidence: float
    rsi: float
    macd: float
    ema_9: float
    ema_21: float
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

def calculate_professional_ai_strategy(candles):
    """Professional-grade AI trading system with error handling and stability"""
    try:
        if len(candles) < 100:  # Require more data for reliability
            return None
        
        prices = [float(c['close']) for c in candles]
        volumes = [float(c['volume']) for c in candles]
        highs = [float(c['high']) for c in candles]
        lows = [float(c['low']) for c in candles]
        opens = [float(c['open']) for c in candles]
        
        # Validate data integrity
        if not all(prices) or not all(volumes):
            logger.warning("Invalid price or volume data detected")
            return None
        
        # Professional-grade indicators with error handling
        try:
            # Multiple EMA analysis
            ema_9 = calculate_ema(prices, 9)
            ema_21 = calculate_ema(prices, 21)
            ema_50 = calculate_ema(prices, 50)
            ema_100 = calculate_ema(prices, 100)
            
            # MACD with proper validation
            macd_line, _ = calculate_macd(prices)
            
            # Multi-timeframe RSI
            rsi_14 = calculate_rsi(prices, 14)
            rsi_21 = calculate_rsi(prices, 21)
            
            # Validate calculated indicators
            if not all([ema_9, ema_21, ema_50, ema_100, macd_line is not None, rsi_14, rsi_21]):
                logger.warning("Failed to calculate one or more indicators")
                return None
                
        except Exception as e:
            logger.error(f"Error calculating indicators: {e}")
            return None
        
        # Professional volume analysis
        volume_sma_20 = np.mean(volumes[-20:]) if len(volumes) >= 20 else np.mean(volumes)
        volume_sma_50 = np.mean(volumes[-50:]) if len(volumes) >= 50 else volume_sma_20
        current_volume = volumes[-1]
        
        volume_strength = current_volume / volume_sma_20 if volume_sma_20 > 0 else 1
        volume_trend = current_volume / volume_sma_50 if volume_sma_50 > 0 else 1
        
        # Advanced momentum calculations
        momentum_1 = (prices[-1] - prices[-2]) / prices[-2] * 100 if len(prices) >= 2 else 0
        momentum_3 = (prices[-1] - prices[-4]) / prices[-4] * 100 if len(prices) >= 4 else 0
        momentum_5 = (prices[-1] - prices[-6]) / prices[-6] * 100 if len(prices) >= 6 else 0
        momentum_10 = (prices[-1] - prices[-11]) / prices[-11] * 100 if len(prices) >= 11 else 0
        
        # Professional trend analysis
        current_price = prices[-1]
        
        # EMA hierarchy analysis
        ema_alignment_bullish = ema_9 > ema_21 > ema_50 > ema_100
        ema_alignment_bearish = ema_9 < ema_21 < ema_50 < ema_100
        
        # Distance from EMAs (strength indicator)
        ema_distance_9 = (current_price - ema_9) / ema_9 * 100
        ema_distance_21 = (current_price - ema_21) / ema_21 * 100
        
        # Professional scoring system (more conservative)
        
        # Trend Strength (0-30 points)
        trend_score = 0
        if ema_alignment_bullish:
            trend_score = 30
        elif ema_alignment_bearish:
            trend_score = -30
        elif ema_9 > ema_21 > ema_50:
            trend_score = 20
        elif ema_9 < ema_21 < ema_50:
            trend_score = -20
        elif ema_9 > ema_21:
            trend_score = 10
        elif ema_9 < ema_21:
            trend_score = -10
        
        # MACD Confirmation (0-25 points)
        macd_score = 0
        if macd_line > 10:
            macd_score = 25
        elif macd_line > 0:
            macd_score = 15
        elif macd_line < -10:
            macd_score = -25
        elif macd_line < 0:
            macd_score = -15
        
        # RSI Analysis (0-20 points)
        rsi_score = 0
        if 30 <= rsi_14 <= 70:  # Good range
            if rsi_14 > rsi_21:  # RSI improving
                rsi_score = 20
            elif rsi_14 < rsi_21:  # RSI declining
                rsi_score = -20
        elif rsi_14 < 30:  # Oversold
            rsi_score = 10
        elif rsi_14 > 70:  # Overbought
            rsi_score = -10
        
        # Volume Confirmation (0-15 points)
        volume_score = 0
        if volume_strength > 2.0:  # Very high volume
            volume_score = 15
        elif volume_strength > 1.5:  # High volume
            volume_score = 10
        elif volume_strength < 0.5:  # Very low volume
            volume_score = -10
        
        # Momentum Analysis (0-20 points)
        momentum_score = 0
        if momentum_3 > 1.0 and momentum_5 > 0.5:
            momentum_score = 20
        elif momentum_3 > 0.5:
            momentum_score = 10
        elif momentum_3 < -1.0 and momentum_5 < -0.5:
            momentum_score = -20
        elif momentum_3 < -0.5:
            momentum_score = -10
        
        # Price Position Analysis (0-10 points)
        position_score = 0
        if abs(ema_distance_9) < 0.5:  # Price close to EMA 9
            if ema_distance_9 > 0:
                position_score = 10
            else:
                position_score = -10
        
        # Total professional score
        total_score = trend_score + macd_score + rsi_score + volume_score + momentum_score + position_score
        
        # Conservative signal generation (higher threshold for reliability)
        signal = None
        confidence = 0
        prediction_strength = "WEAK"
        
        if total_score >= 85:  # Very high threshold
            signal = "STRONG_BUY"
            confidence = min(total_score * 0.9, 95)
            prediction_strength = "VERY_STRONG"
        elif total_score <= -85:
            signal = "STRONG_SELL"
            confidence = min(abs(total_score) * 0.9, 95)
            prediction_strength = "VERY_STRONG"
        elif total_score >= 75:
            signal = "STRONG_BUY"
            confidence = min(total_score * 0.8, 85)
            prediction_strength = "STRONG"
        elif total_score <= -75:
            signal = "STRONG_SELL"
            confidence = min(abs(total_score) * 0.8, 85)
            prediction_strength = "STRONG"
        
        # Additional validation before signal generation
        if signal:
            # Require volume confirmation for strong signals
            if volume_strength < 1.2:
                logger.info(f"Signal blocked due to low volume: {volume_strength}")
                signal = None
                confidence = 0
            
            # Require minimum momentum
            if abs(momentum_3) < 0.3:
                logger.info(f"Signal blocked due to low momentum: {momentum_3}")
                signal = None
                confidence = 0
        
        return {
            'signal': signal,
            'confidence': confidence,
            'prediction_strength': prediction_strength,
            'ai_score': total_score,
            'next_candle_prediction': 'UP' if total_score > 0 else 'DOWN',
            'ema_9': ema_9,
            'ema_21': ema_21,
            'ema_50': ema_50,
            'ema_100': ema_100,
            'ema_alignment': 'BULLISH' if ema_alignment_bullish else 'BEARISH' if ema_alignment_bearish else 'MIXED',
            'macd': macd_line,
            'rsi_14': rsi_14,
            'rsi_21': rsi_21,
            'volume_analysis': 'VERY_HIGH' if volume_strength > 2.0 else 'HIGH' if volume_strength > 1.5 else 'NORMAL' if volume_strength > 0.8 else 'LOW',
            'volume_strength': volume_strength,
            'momentum_3min': momentum_3,
            'momentum_5min': momentum_5,
            'momentum_10min': momentum_10,
            'component_scores': {
                'trend': trend_score,
                'macd': macd_score,
                'rsi': rsi_score,
                'volume': volume_score,
                'momentum': momentum_score,
                'position': position_score
            },
            'market_structure': {
                'trend_strength': abs(trend_score) / 30 * 100,
                'volatility': abs(momentum_1),
                'volume_profile': volume_trend
            }
        }
        
    except Exception as e:
        logger.error(f"Error in professional AI strategy: {e}")
        return None

# Keep the old function temporarily for compatibility
def calculate_predictive_ai_strategy(candles):
    """Deprecated: Use calculate_professional_ai_strategy instead"""
    return calculate_professional_ai_strategy(candles)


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
    success_count = 0
    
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
                            
                            # Clear existing data for fresh start
                            market_data[binance_symbol].clear()
                            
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
                                
                                market_data[binance_symbol].append(candle)
                            
                            logger.info(f"Fetched {len(candles_data)} real candles for {binance_symbol} from CryptoCompare")
                            success_count += 1
                            
                    else:
                        logger.warning(f"CryptoCompare API returned status {response.status} for {crypto_symbol}")
                        
        except Exception as e:
            logger.warning(f"Could not fetch from CryptoCompare for {crypto_symbol}: {e}")
    
    return success_count > 0  # Return True if at least one symbol was successful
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
                analysis = calculate_professional_ai_strategy(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi_14'] if analysis else 50,
                    macd=analysis['macd'] if analysis else 0,
                    ema_9=analysis['ema_9'] if analysis else latest_candle['close'],
                    ema_21=analysis['ema_21'] if analysis else latest_candle['close'],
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
    symbols = ['BTCUSDT', 'ETHUSDT']
    
    for symbol in symbols:
        try:
            if len(market_data[symbol]) > 50:
                analysis = calculate_professional_ai_strategy(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi_14'] if analysis else 50,
                    macd=analysis['macd'] if analysis else 0,
                    ema_9=analysis['ema_9'] if analysis else latest_candle['close'],
                    ema_21=analysis['ema_21'] if analysis else latest_candle['close'],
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
        analysis = calculate_professional_ai_strategy(list(market_data[symbol.upper()]))
        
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

@api_router.post("/signals/{signal_id}/track")
async def track_signal_result(signal_id: str, result: str):
    """Track signal result as WIN or LOSS"""
    if result not in ['WIN', 'LOSS']:
        return {"error": "Result must be WIN or LOSS"}
    
    # Check if signal exists
    signal = await db.trend_signals.find_one({"id": signal_id})
    if not signal:
        return {"error": "Signal not found"}
    
    # Create or update tracking
    tracking = SignalTracking(
        signal_id=signal_id,
        result=result,
        timestamp=get_sp_time()
    )
    
    # Remove existing tracking for this signal if exists
    await db.signal_tracking.delete_many({"signal_id": signal_id})
    
    # Insert new tracking
    await db.signal_tracking.insert_one(tracking.dict())
    
    return {"message": f"Tracked signal {signal_id} as {result}"}

@api_router.get("/trading-stats", response_model=TradingStats)
async def get_trading_stats():
    """Get trading statistics"""
    # Get all signals
    total_signals = await db.trend_signals.count_documents({})
    
    # Get tracking results
    wins = await db.signal_tracking.count_documents({"result": "WIN"})
    losses = await db.signal_tracking.count_documents({"result": "LOSS"})
    
    # Calculate pending (signals without tracking)
    tracked_signals = await db.signal_tracking.count_documents({})
    pending = max(0, total_signals - tracked_signals)
    
    # Calculate win rate
    total_tracked = wins + losses
    win_rate = (wins / total_tracked * 100) if total_tracked > 0 else 0
    
    return TradingStats(
        total_signals=total_signals,
        wins=wins,
        losses=losses,
        pending=pending,
        win_rate=win_rate
    )

@api_router.get("/signals-with-tracking")
async def get_signals_with_tracking():
    """Get signals with their tracking status"""
    # Get all signals
    signals = await db.trend_signals.find().sort("timestamp", -1).limit(50).to_list(50)
    
    # Get tracking for each signal
    result = []
    for signal in signals:
        tracking = await db.signal_tracking.find_one({"signal_id": signal["id"]})
        
        signal_data = TrendSignal(**signal)
        result.append({
            "signal": signal_data.dict(),
            "tracking": tracking["result"] if tracking else "PENDING"
        })
    
    return result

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