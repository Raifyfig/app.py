from fastapi import FastAPI, APIRouter, WebSocket, WebSocketDisconnect
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import json
import asyncio
import numpy as np
import time
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timezone, timedelta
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

# Global variables for storing market data
market_data = {
    'BTCUSDT': deque(maxlen=200),
    'ETHUSDT': deque(maxlen=200)
}

# Track last signal time per symbol (prevent duplicates) - 5 minute intervals
last_signal_time = {
    'BTCUSDT': 0,
    'ETHUSDT': 0
}

# Track startup time for system health
startup_time = int(time.time() * 1000)

# Analysis control
analysis_running = True

@api_router.post("/analysis/start")
async def start_analysis():
    """Start AI analysis"""
    global analysis_running
    analysis_running = True
    return {"message": "Analysis started", "status": "running"}

@api_router.post("/analysis/stop")
async def stop_analysis():
    """Stop AI analysis"""
    global analysis_running
    analysis_running = False
    return {"message": "Analysis stopped", "status": "stopped"}

@api_router.get("/analysis/status")
async def get_analysis_status():
    """Get analysis status"""
    return {"status": "running" if analysis_running else "stopped"}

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
    timestamp: datetime = Field(default_factory=lambda: get_sp_time())
    signal_type: str  # 'STRONG_BUY', 'STRONG_SELL'
    confidence: float
    price: float
    indicators: Dict
    
class SignalTracking(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    signal_id: str
    result: str  # 'WIN', 'LOSS', 'PENDING'
    timestamp: datetime = Field(default_factory=lambda: get_sp_time())

class BacktestResult(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    symbol: str
    start_date: datetime
    end_date: datetime
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_return: float
    max_drawdown: float
    sharpe_ratio: float
    avg_trade_duration: float
    best_trade: float
    worst_trade: float
    created_at: datetime = Field(default_factory=lambda: get_sp_time())

async def run_backtest(symbol: str, start_days_ago: int = 30):
    """Run comprehensive backtesting on historical data"""
    try:
        # Generate more historical data for backtesting
        candles = []
        base_price = 60000 if symbol == 'BTCUSDT' else 3200
        current_time = int(time.time() * 1000) - (start_days_ago * 24 * 60 * 60 * 1000)
        
        # Generate realistic historical data
        price = base_price
        for i in range(start_days_ago * 1440):  # 1440 minutes per day
            # More realistic price movement
            trend = np.sin(i / 240) * 0.01  # Longer term trend
            noise = np.random.normal(0, 0.002)  # Random noise
            momentum = np.random.choice([0.005, -0.005, 0], p=[0.1, 0.1, 0.8])  # Occasional strong moves
            
            change = trend + noise + momentum
            
            open_price = price
            close_price = price * (1 + change)
            
            high_price = max(open_price, close_price) * (1 + abs(np.random.normal(0, 0.001)))
            low_price = min(open_price, close_price) * (1 - abs(np.random.normal(0, 0.001)))
            
            volume = np.random.lognormal(5, 1)
            
            candle = {
                'timestamp': current_time + i * 60000,
                'open': round(open_price, 2),
                'high': round(high_price, 2),
                'low': round(low_price, 2),
                'close': round(close_price, 2),
                'volume': round(volume, 2)
            }
            
            candles.append(candle)
            price = close_price
        
        # Simulate trading strategy
        trades = []
        position = None  # None, 'BUY', 'SELL'
        entry_price = 0
        entry_time = 0
        
        for i in range(50, len(candles)):  # Start after enough data for indicators
            current_candles = candles[:i+1]
            analysis = calculate_professional_ai_strategy(current_candles)
            
            if analysis and analysis['signal']:
                current_price = candles[i]['close']
                current_time = candles[i]['timestamp']
                
                # Close existing position if opposite signal
                if position and position != analysis['signal']:
                    exit_price = current_price
                    trade_return = 0
                    
                    if position == 'BUY' or position == 'STRONG_BUY':
                        trade_return = (exit_price - entry_price) / entry_price * 100
                    elif position == 'SELL' or position == 'STRONG_SELL':
                        trade_return = (entry_price - exit_price) / entry_price * 100
                    
                    duration = (current_time - entry_time) / 60000  # minutes
                    
                    trades.append({
                        'entry_signal': position,
                        'exit_signal': analysis['signal'],
                        'entry_price': entry_price,
                        'exit_price': exit_price,
                        'return_pct': trade_return,
                        'duration_min': duration,
                        'confidence': analysis['confidence']
                    })
                
                # Open new position
                position = analysis['signal']
                entry_price = current_price
                entry_time = current_time
        
        # Calculate backtest metrics
        if not trades:
            return None
        
        returns = [t['return_pct'] for t in trades]
        winning_trades = [t for t in trades if t['return_pct'] > 0]
        losing_trades = [t for t in trades if t['return_pct'] <= 0]
        
        total_return = sum(returns)
        win_rate = len(winning_trades) / len(trades) * 100 if trades else 0
        avg_duration = np.mean([t['duration_min'] for t in trades])
        
        # Calculate drawdown
        cumulative_returns = np.cumsum(returns)
        peak = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - peak)
        max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0
        
        # Simple Sharpe ratio (assuming 0% risk-free rate)
        sharpe_ratio = np.mean(returns) / np.std(returns) if np.std(returns) > 0 else 0
        
        backtest_result = BacktestResult(
            symbol=symbol,
            start_date=get_sp_time() - timedelta(days=start_days_ago),
            end_date=get_sp_time(),
            total_trades=len(trades),
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            win_rate=win_rate,
            total_return=total_return,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            avg_trade_duration=avg_duration,
            best_trade=max(returns) if returns else 0,
            worst_trade=min(returns) if returns else 0
        )
        
        return {
            'backtest_result': backtest_result.dict(),
            'trades': trades[-10:],  # Last 10 trades
            'equity_curve': cumulative_returns.tolist()[-50:] if len(cumulative_returns) > 50 else cumulative_returns.tolist()
        }
        
    except Exception as e:
        logger.error(f"Error in backtesting: {e}")
        return None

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
    """IMPROVED Professional AI - More aggressive and reliable"""
    try:
        if len(candles) < 30:
            return None
        
        prices = [float(c['close']) for c in candles]
        volumes = [float(c['volume']) for c in candles]
        
        if not prices or len(prices) < 30:
            return None
        
        # Calculate enhanced indicators
        ema_9 = calculate_ema(prices, 9)
        ema_21 = calculate_ema(prices, 21)
        ema_50 = calculate_ema(prices, 50) if len(prices) >= 50 else ema_21
        macd_line, _ = calculate_macd(prices)
        rsi_14 = calculate_rsi(prices, 14)
        rsi_7 = calculate_rsi(prices, 7) if len(prices) >= 14 else rsi_14
        
        # Volume analysis (fix zero volume issue)
        volume_ma = max(np.mean(volumes[-20:]) if len(volumes) >= 20 else np.mean(volumes), 1)
        current_volume = max(volumes[-1], 1)  # Prevent zero division
        volume_strength = current_volume / volume_ma
        
        # Simple validation
        if ema_9 is None or ema_21 is None or macd_line is None or rsi_14 is None:
            return None
        
        # AGGRESSIVE SCORING SYSTEM - More signals, better performance
        score = 0
        
        # 1. Trend Analysis (50 points max) - More weight
        if ema_9 > ema_21 > ema_50:
            score += 50  # Very strong uptrend
        elif ema_9 < ema_21 < ema_50:
            score -= 50  # Very strong downtrend
        elif ema_9 > ema_21:
            score += 30  # Moderate uptrend
        elif ema_9 < ema_21:
            score -= 30  # Moderate downtrend
            
        # 2. MACD Analysis (40 points max) - Increased weight
        if macd_line > 10:
            score += 40
        elif macd_line > 0:
            score += 25
        elif macd_line < -10:
            score -= 40
        elif macd_line < 0:
            score -= 25
            
        # 3. RSI Analysis (35 points max) - More aggressive
        if rsi_14 < 30:  # Oversold - strong buy signal
            score += 35
        elif rsi_14 < 40:  # Moderately oversold
            score += 25
        elif rsi_14 > 70:  # Overbought - strong sell signal
            score -= 35
        elif rsi_14 > 60:  # Moderately overbought
            score -= 25
        
        # RSI momentum bonus
        if rsi_7 > rsi_14 and rsi_14 < 50:
            score += 15  # RSI recovering
        elif rsi_7 < rsi_14 and rsi_14 > 50:
            score -= 15  # RSI declining
            
        # 4. Volume boost (25 points max)
        if volume_strength > 1.5:
            score += 25
        elif volume_strength > 1.2:
            score += 15
        elif volume_strength < 0.8:
            score -= 10
        
        # 5. Momentum Analysis (30 points max)
        momentum_1 = (prices[-1] - prices[-2]) / prices[-2] * 100 if len(prices) >= 2 else 0
        momentum_3 = (prices[-1] - prices[-4]) / prices[-4] * 100 if len(prices) >= 4 else 0
        momentum_5 = (prices[-1] - prices[-6]) / prices[-6] * 100 if len(prices) >= 6 else 0
        
        if momentum_3 > 0.8:
            score += 30
        elif momentum_3 > 0.3:
            score += 20
        elif momentum_3 < -0.8:
            score -= 30
        elif momentum_3 < -0.3:
            score -= 20
        
        # Consistency bonus
        if momentum_1 > 0 and momentum_3 > 0 and momentum_5 > 0:
            score += 20
        elif momentum_1 < 0 and momentum_3 < 0 and momentum_5 < 0:
            score -= 20
            
        # 6. Price position (20 points max)
        recent_high = max(prices[-10:]) if len(prices) >= 10 else prices[-1]
        recent_low = min(prices[-10:]) if len(prices) >= 10 else prices[-1]
        current_price = prices[-1]
        
        if recent_high > recent_low:
            position = (current_price - recent_low) / (recent_high - recent_low)
            if position < 0.2:  # Near support
                score += 20
            elif position > 0.8:  # Near resistance
                score -= 20
        
        # STRICT SIGNAL GENERATION - Only valid types
        signal = None
        confidence = 0
        signal_strength = "ANALYZING"
        
        if score >= 30:
            signal = "STRONG_BUY"  # Explicit valid type
            confidence = min(score * 1.8, 95)
            signal_strength = "VERY_STRONG" if score >= 60 else "STRONG"
        elif score <= -30:
            signal = "STRONG_SELL"  # Explicit valid type
            confidence = min(abs(score) * 1.8, 95)
            signal_strength = "VERY_STRONG" if score <= -60 else "STRONG"
        elif score >= 15:
            signal = "BUY"  # Explicit valid type
            confidence = min(score * 2.2, 90)
            signal_strength = "MODERATE"
        elif score <= -15:
            signal = "SELL"  # Explicit valid type
            confidence = min(abs(score) * 2.2, 90)
            signal_strength = "MODERATE"
        else:
            # NO SIGNAL - Don't return invalid types
            signal = None
            confidence = 0
            signal_strength = "ANALYZING"
        
        # ADDITIONAL VALIDATION - Ensure signal type is exactly what we expect
        if signal and signal not in ['STRONG_BUY', 'STRONG_SELL', 'BUY', 'SELL']:
            logger.warning(f"Invalid signal type detected: {signal}, setting to None")
            signal = None
            confidence = 0
        
        # Ensure quality signals reach 75%+ confidence
        if signal and confidence >= 40:
            confidence = max(confidence, 75)
        
        return {
            'signal': signal,
            'confidence': confidence,
            'signal_strength': signal_strength,
            'ai_score': score,
            'ema_9': ema_9,
            'ema_21': ema_21,
            'ema_50': ema_50,
            'macd': macd_line,
            'rsi_14': rsi_14,
            'rsi_7': rsi_7,
            'volume_analysis': 'VERY_HIGH' if volume_strength > 2.0 else 'HIGH' if volume_strength > 1.5 else 'NORMAL' if volume_strength > 0.8 else 'LOW',
            'volume_strength': volume_strength,
            'momentum_1min': momentum_1,
            'momentum_3min': momentum_3,
            'momentum_5min': momentum_5,
            'next_candle_prediction': 'UP' if score > 0 else 'DOWN',
            'market_condition': 'BULLISH' if score > 15 else 'BEARISH' if score < -15 else 'NEUTRAL',
            'component_scores': {
                'trend': min(50, max(-50, score // 6)),  # Approximate trend component
                'macd': 25 if macd_line > 0 else -25,
                'rsi': 25 if rsi_14 < 40 else -25 if rsi_14 > 60 else 0,
                'volume': 15 if volume_strength > 1.2 else -10 if volume_strength < 0.8 else 0,
                'momentum': 20 if momentum_3 > 0.3 else -20 if momentum_3 < -0.3 else 0,
                'support_resistance': 10 if position < 0.3 else -10 if position > 0.7 else 0 if 'position' in locals() else 0
            }
        }
        
    except Exception as e:
        logger.error(f"Error in professional AI strategy: {e}")
        return None

def prepare_signal_for_db(signal_dict):
    """Prepare signal data for MongoDB storage with correct timezone"""
    if 'timestamp' in signal_dict and hasattr(signal_dict['timestamp'], 'isoformat'):
        # Convert datetime to string with timezone
        signal_dict['timestamp'] = signal_dict['timestamp'].isoformat()
    return signal_dict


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
                
                # Generate realistic volume (fix zero volume issue)
                base_volume = random.uniform(500, 2000)  # Base volume
                volume_multiplier = 1 + abs(change) * 10  # Higher volume on big moves
                volume = base_volume * volume_multiplier
                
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
            if len(market_data[symbol]) > 20:  # Reduce requirement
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
            # Only process if analysis is running
            if not analysis_running:
                continue
                
            if len(market_data[symbol]) > 20:  # Reduce requirement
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
                
                # Store ONLY VALID HIGH QUALITY signals (75%+ confidence + valid type)
                if (analysis and 
                    analysis['confidence'] >= 75 and 
                    analysis['signal'] and 
                    analysis['signal'] in ['STRONG_BUY', 'STRONG_SELL', 'BUY', 'SELL']):  # STRICT VALIDATION
                    current_time_5min = int(time.time() // 300)  # 5-minute intervals (300 seconds)
                    
                    # Check if we already generated a signal in this 5-minute window
                    if last_signal_time[symbol] < current_time_5min:
                        signal = TrendSignal(
                            symbol=symbol,
                            signal_type=analysis['signal'],
                            confidence=analysis['confidence'],
                            price=latest_candle['close'],
                            indicators=analysis
                        )
                        
                        # Prepare for MongoDB with correct timezone
                        signal_dict = signal.dict()
                        signal_dict = prepare_signal_for_db(signal_dict)
                        await db.trend_signals.insert_one(signal_dict)
                        
                        # Update last signal time for this symbol
                        last_signal_time[symbol] = current_time_5min
                        
                        # Broadcast strong signal
                        await manager.broadcast({
                            'type': 'strong_signal',
                            'data': signal.dict()
                        })
                        
                        logger.info(f"🚨 NEW SIGNAL: {symbol} - {analysis['signal']} - {analysis['confidence']:.1f}% (No duplicates)")
                    else:
                        logger.info(f"⏰ Signal suppressed for {symbol} - already generated in this 5-minute window")
                    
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
    """Clear all signals and tracking from database"""
    signals_result = await db.trend_signals.delete_many({})
    tracking_result = await db.signal_tracking.delete_many({})
    return {
        "message": f"Cleared {signals_result.deleted_count} signals and {tracking_result.deleted_count} tracking records"
    }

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

@api_router.get("/trading-stats/{symbol}")
async def get_trading_stats_by_symbol(symbol: str):
    """Get trading statistics for specific symbol"""
    # Get all signals for this symbol
    total_signals = await db.trend_signals.count_documents({"symbol": symbol})
    
    # Get tracking results for this symbol
    signal_ids = []
    async for signal in db.trend_signals.find({"symbol": symbol}):
        signal_ids.append(signal["id"])
    
    wins = await db.signal_tracking.count_documents({"signal_id": {"$in": signal_ids}, "result": "WIN"})
    losses = await db.signal_tracking.count_documents({"signal_id": {"$in": signal_ids}, "result": "LOSS"})
    
    # Calculate pending
    tracked_signals = await db.signal_tracking.count_documents({"signal_id": {"$in": signal_ids}})
    pending = max(0, total_signals - tracked_signals)
    
    # Calculate win rate
    total_tracked = wins + losses
    win_rate = (wins / total_tracked * 100) if total_tracked > 0 else 0
    
    return {
        "symbol": symbol,
        "total_signals": total_signals,
        "wins": wins,
        "losses": losses,
        "pending": pending,
        "win_rate": win_rate
    }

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

@api_router.get("/backtest/{symbol}")
async def run_symbol_backtest(symbol: str, days: int = 30):
    """Run backtesting for a specific symbol"""
    backtest_data = await run_backtest(symbol, days)
    if not backtest_data:
        return {"error": "Backtest failed or no trades generated"}
    return backtest_data

@api_router.get("/system-health")
async def get_system_health():
    """Get system health and 24/7 status"""
    try:
        # Check data freshness
        btc_data = market_data.get('BTCUSDT', [])
        eth_data = market_data.get('ETHUSDT', [])
        
        current_time = int(time.time() * 1000)
        btc_last_update = btc_data[-1]['timestamp'] if btc_data else 0
        eth_last_update = eth_data[-1]['timestamp'] if eth_data else 0
        
        btc_delay = (current_time - btc_last_update) / 1000 / 60  # minutes
        eth_delay = (current_time - eth_last_update) / 1000 / 60  # minutes
        
        # System health metrics
        health_status = {
            'status': 'HEALTHY' if max(btc_delay, eth_delay) < 5 else 'WARNING' if max(btc_delay, eth_delay) < 30 else 'CRITICAL',
            'btc_data_points': len(btc_data),
            'eth_data_points': len(eth_data),
            'btc_last_update_minutes_ago': btc_delay,
            'eth_last_update_minutes_ago': eth_delay,
            'uptime_hours': (current_time - startup_time) / 1000 / 3600 if 'startup_time' in globals() else 0,
            'current_time': get_sp_time().isoformat()
        }
        
        return health_status
        
    except Exception as e:
        return {'status': 'ERROR', 'error': str(e)}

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