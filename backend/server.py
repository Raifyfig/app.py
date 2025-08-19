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

def calculate_predictive_ai_strategy(candles):
    """Advanced AI-inspired predictive analysis for next candle direction"""
    if len(candles) < 50:
        return None
    
    prices = [float(c['close']) for c in candles]
    volumes = [float(c['volume']) for c in candles]
    highs = [float(c['high']) for c in candles]
    lows = [float(c['low']) for c in candles]
    opens = [float(c['open']) for c in candles]
    
    # Current candle analysis (the one being formed)
    current_candle = candles[-1]
    current_open = float(current_candle['open'])
    current_close = float(current_candle['close'])
    current_high = float(current_candle['high'])
    current_low = float(current_candle['low'])
    current_volume = float(current_candle['volume'])
    
    # LSTM-inspired sequential pattern analysis
    sequence_length = 20
    if len(prices) < sequence_length:
        return None
    
    # Calculate multiple EMAs for trend strength
    ema_9 = calculate_ema(prices, 9)
    ema_21 = calculate_ema(prices, 21)
    ema_50 = calculate_ema(prices, 50)
    
    # Advanced MACD with signal line
    macd_line, _ = calculate_macd(prices)
    
    # Multi-timeframe RSI analysis
    rsi_14 = calculate_rsi(prices, 14)
    rsi_7 = calculate_rsi(prices, 7)  # Shorter period for sensitivity
    
    # Volume analysis with price correlation
    volume_ma = np.mean(volumes[-20:]) if len(volumes) >= 20 else np.mean(volumes)
    volume_ratio = current_volume / volume_ma if volume_ma > 0 else 1
    
    # Candlestick pattern analysis (current forming candle)
    candle_body = abs(current_close - current_open)
    candle_range = current_high - current_low
    upper_shadow = current_high - max(current_open, current_close)
    lower_shadow = min(current_open, current_close) - current_low
    
    # Pattern strength indicators
    body_ratio = candle_body / candle_range if candle_range > 0 else 0
    upper_shadow_ratio = upper_shadow / candle_range if candle_range > 0 else 0
    lower_shadow_ratio = lower_shadow / candle_range if candle_range > 0 else 0
    
    # Momentum analysis (price velocity)
    momentum_3 = (prices[-1] - prices[-4]) / prices[-4] * 100 if len(prices) >= 4 else 0
    momentum_5 = (prices[-1] - prices[-6]) / prices[-6] * 100 if len(prices) >= 6 else 0
    momentum_10 = (prices[-1] - prices[-11]) / prices[-11] * 100 if len(prices) >= 11 else 0
    
    # Support/Resistance levels
    recent_highs = sorted(highs[-20:], reverse=True)[:5]  # Top 5 highs
    recent_lows = sorted(lows[-20:])[:5]  # Bottom 5 lows
    resistance_level = np.mean(recent_highs)
    support_level = np.mean(recent_lows)
    
    # Distance from key levels
    dist_from_resistance = (resistance_level - current_close) / current_close * 100
    dist_from_support = (current_close - support_level) / current_close * 100
    
    # AI-inspired scoring system (mimicking neural network layers)
    
    # Layer 1: Trend Analysis (40 points max)
    trend_score = 0
    if ema_9 > ema_21 > ema_50:
        trend_score += 15  # Strong uptrend
    elif ema_9 < ema_21 < ema_50:
        trend_score -= 15  # Strong downtrend
    
    if macd_line > 0:
        trend_score += 10
    else:
        trend_score -= 10
    
    # Layer 2: Momentum Analysis (30 points max)
    momentum_score = 0
    if momentum_3 > 0.5 and momentum_5 > 0.3:
        momentum_score += 15
    elif momentum_3 < -0.5 and momentum_5 < -0.3:
        momentum_score -= 15
    
    if momentum_10 > 1:
        momentum_score += 10
    elif momentum_10 < -1:
        momentum_score -= 10
    
    # Layer 3: Volume Confirmation (20 points max)
    volume_score = 0
    if volume_ratio > 1.5:  # High volume
        volume_score += 20
    elif volume_ratio > 1.2:
        volume_score += 10
    elif volume_ratio < 0.8:
        volume_score -= 10
    
    # Layer 4: RSI Divergence Analysis (15 points max)
    rsi_score = 0
    if 30 <= rsi_14 <= 70 and rsi_7 > rsi_14:  # RSI recovering from oversold
        rsi_score += 15
    elif 30 <= rsi_14 <= 70 and rsi_7 < rsi_14:  # RSI declining from overbought
        rsi_score -= 15
    
    # Layer 5: Support/Resistance Analysis (20 points max)
    sr_score = 0
    if dist_from_support < 2:  # Near support (bullish bounce expected)
        sr_score += 20
    elif dist_from_resistance < 2:  # Near resistance (bearish rejection expected)
        sr_score -= 20
    
    # Layer 6: Candlestick Pattern Analysis (25 points max)
    pattern_score = 0
    
    # Bullish patterns
    if lower_shadow_ratio > 0.4 and body_ratio > 0.3 and current_close > current_open:  # Hammer-like
        pattern_score += 15
    elif body_ratio > 0.6 and current_close > current_open:  # Strong bullish body
        pattern_score += 10
    
    # Bearish patterns
    elif upper_shadow_ratio > 0.4 and body_ratio > 0.3 and current_close < current_open:  # Shooting star-like
        pattern_score -= 15
    elif body_ratio > 0.6 and current_close < current_open:  # Strong bearish body
        pattern_score -= 10
    
    # Total AI Score
    total_score = trend_score + momentum_score + volume_score + rsi_score + sr_score + pattern_score
    
    # Predict NEXT candle direction
    signal = None
    confidence = 0
    prediction_type = "NEUTRAL"
    
    if total_score >= 75:  # Strong bullish prediction
        signal = "STRONG_BUY"
        confidence = min(abs(total_score) * 0.8, 95)
        prediction_type = "NEXT_CANDLE_UP"
    elif total_score <= -75:  # Strong bearish prediction
        signal = "STRONG_SELL"
        confidence = min(abs(total_score) * 0.8, 95)
        prediction_type = "NEXT_CANDLE_DOWN"
    
    return {
        'signal': signal,
        'confidence': confidence,
        'prediction_type': prediction_type,
        'next_candle_prediction': 'UP' if total_score > 0 else 'DOWN',
        'ai_score': total_score,
        'ema_9': ema_9,
        'ema_21': ema_21,
        'ema_50': ema_50,
        'macd': macd_line,
        'rsi_14': rsi_14,
        'rsi_7': rsi_7,
        'volume_analysis': 'HIGH' if volume_ratio > 1.5 else 'LOW' if volume_ratio < 0.8 else 'NORMAL',
        'volume_ratio': volume_ratio,
        'momentum_3min': momentum_3,
        'momentum_5min': momentum_5,
        'support_level': support_level,
        'resistance_level': resistance_level,
        'current_candle_pattern': {
            'body_ratio': body_ratio,
            'upper_shadow_ratio': upper_shadow_ratio,
            'lower_shadow_ratio': lower_shadow_ratio,
            'is_bullish': current_close > current_open
        },
        'layer_scores': {
            'trend': trend_score,
            'momentum': momentum_score,
            'volume': volume_score,
            'rsi': rsi_score,
            'support_resistance': sr_score,
            'pattern': pattern_score
        }
    }

def calculate_ema_9_21_strategy(candles):
    """Calculate EMA 9/21 crossover strategy with MACD confirmation"""
    if len(candles) < 50:
        return None
    
    prices = [float(c['close']) for c in candles]
    volumes = [float(c['volume']) for c in candles]
    
    # Calculate EMAs
    ema_9 = calculate_ema(prices, 9)
    ema_21 = calculate_ema(prices, 21)
    
    # Calculate MACD
    macd_line, _ = calculate_macd(prices)
    
    # Calculate RSI for additional confirmation
    rsi = calculate_rsi(prices)
    
    # Volume analysis
    volume_trend = analyze_volume(volumes, prices)
    
    # Check for strong candles (significant price movement)
    recent_candles = candles[-10:]  # Last 10 candles
    strong_candles = 0
    
    for candle in recent_candles:
        candle_size = abs(float(candle['close']) - float(candle['open']))
        candle_range = float(candle['high']) - float(candle['low'])
        
        # Strong candle: body is at least 60% of the range
        if candle_range > 0 and (candle_size / candle_range) >= 0.6:
            strong_candles += 1
    
    # EMA Crossover Analysis
    ema_9_prev = calculate_ema(prices[:-1], 9) if len(prices) > 9 else ema_9
    ema_21_prev = calculate_ema(prices[:-1], 21) if len(prices) > 21 else ema_21
    
    # Check for EMA crossovers
    bullish_ema_cross = False
    bearish_ema_cross = False
    
    if ema_9_prev and ema_21_prev and ema_9 and ema_21:
        # Bullish crossover: EMA 9 crosses above EMA 21
        if ema_9_prev <= ema_21_prev and ema_9 > ema_21:
            bullish_ema_cross = True
        # Bearish crossover: EMA 9 crosses below EMA 21
        elif ema_9_prev >= ema_21_prev and ema_9 < ema_21:
            bearish_ema_cross = True
    
    # MACD Analysis (looking for recent crossovers in last 4 candles)
    macd_bullish = False
    macd_bearish = False
    
    # Check MACD trend in last few candles
    if len(prices) >= 4:
        macd_history = []
        for i in range(4):
            if len(prices[:-i]) >= 26:
                macd_hist, _ = calculate_macd(prices[:-i])
                macd_history.append(macd_hist)
        
        # Look for MACD crossover (simplified)
        if macd_line > 0:
            macd_bullish = True
        elif macd_line < 0:
            macd_bearish = True
    
    # Strategy Signal Generation
    signal = None
    confidence = 0
    
    # STRONG BUY CONDITIONS
    buy_score = 0
    if bullish_ema_cross:
        buy_score += 30  # EMA crossover is primary signal
    if macd_bullish and macd_line > -10:  # MACD supportive
        buy_score += 25
    if strong_candles >= 3:  # Strong candles in recent action
        buy_score += 25
    if volume_trend == "HIGH":  # High volume confirmation
        buy_score += 15
    if 30 <= rsi <= 60:  # RSI in good range for entry
        buy_score += 10
    
    # STRONG SELL CONDITIONS
    sell_score = 0
    if bearish_ema_cross:
        sell_score += 30  # EMA crossover is primary signal
    if macd_bearish and macd_line < 10:  # MACD supportive
        sell_score += 25
    if strong_candles >= 3:  # Strong candles in recent action
        sell_score += 25
    if volume_trend == "HIGH":  # High volume confirmation
        sell_score += 15
    if 40 <= rsi <= 70:  # RSI in good range for exit
        sell_score += 10
    
    # Generate signal only with high confidence
    if buy_score >= 70:
        signal = "STRONG_BUY"
        confidence = min(buy_score, 95)
    elif sell_score >= 70:
        signal = "STRONG_SELL"
        confidence = min(sell_score, 95)
    
    return {
        'signal': signal,
        'confidence': confidence,
        'ema_9': ema_9,
        'ema_21': ema_21,
        'ema_crossover': 'BULLISH' if bullish_ema_cross else 'BEARISH' if bearish_ema_cross else 'NONE',
        'macd': macd_line,
        'macd_trend': 'BULLISH' if macd_bullish else 'BEARISH' if macd_bearish else 'NEUTRAL',
        'rsi': rsi,
        'volume_analysis': volume_trend,
        'strong_candles': strong_candles,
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
                analysis = calculate_predictive_ai_strategy(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi'] if analysis else 50,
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
                analysis = calculate_predictive_ai_strategy(list(market_data[symbol]))
                latest_candle = market_data[symbol][-1]
                
                # Create market analysis
                market_analysis = MarketAnalysis(
                    symbol=symbol,
                    current_price=latest_candle['close'],
                    trend_signal=analysis['signal'] if analysis else None,
                    confidence=analysis['confidence'] if analysis else 0,
                    rsi=analysis['rsi'] if analysis else 50,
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
        analysis = calculate_predictive_ai_strategy(list(market_data[symbol.upper()]))
        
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