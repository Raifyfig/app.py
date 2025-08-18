import React, { useState, useEffect, useRef } from 'react';
import './App.css';
import { Card, CardContent, CardHeader, CardTitle } from './components/ui/card';
import { Badge } from './components/ui/badge';
import { Button } from './components/ui/button';
import { TrendingUp, TrendingDown, Activity, DollarSign, BarChart3, Zap } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const WS_URL = BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://');

function App() {
  const [marketData, setMarketData] = useState({
    BTCUSDT: null,
    ETHUSDT: null
  });
  const [signals, setSignals] = useState([]);
  const [signalsWithTracking, setSignalsWithTracking] = useState([]);
  const [tradingStats, setTradingStats] = useState(null);
  const [isConnected, setIsConnected] = useState(false);
  const [lastUpdate, setLastUpdate] = useState(null);
  const wsRef = useRef(null);

  useEffect(() => {
    connectWebSocket();
    fetchRecentSignals();
    fetchSignalsWithTracking();
    fetchTradingStats();
    fetchMarketData(); // Fetch initial data
    
    // Fetch market data every 30 seconds
    const interval = setInterval(() => {
      fetchMarketData();
      fetchSignalsWithTracking();
      fetchTradingStats();
    }, 30000);
    
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
      clearInterval(interval);
    };
  }, []);

  const connectWebSocket = () => {
    try {
      wsRef.current = new WebSocket(`${WS_URL}/api/ws`);
      
      wsRef.current.onopen = () => {
        setIsConnected(true);
        console.log('Connected to WebSocket');
      };
      
      wsRef.current.onmessage = (event) => {
        const message = JSON.parse(event.data);
        
        if (message.type === 'market_update') {
          setMarketData(prev => ({
            ...prev,
            [message.data.symbol]: message.data
          }));
          setLastUpdate(new Date());
        }
        
        if (message.type === 'strong_signal') {
          setSignals(prev => [message.data, ...prev.slice(0, 19)]);
          // Show notification for strong signals
          showNotification(message.data);
        }
      };
      
      wsRef.current.onclose = () => {
        setIsConnected(false);
        console.log('WebSocket disconnected');
        // Reconnect after 3 seconds
        setTimeout(connectWebSocket, 3000);
      };
      
      wsRef.current.onerror = (error) => {
        console.error('WebSocket error:', error);
      };
    } catch (error) {
      console.error('Failed to connect WebSocket:', error);
    }
  };

  const fetchMarketData = async () => {
    try {
      const symbols = ['BTCUSDT', 'ETHUSDT'];
      for (const symbol of symbols) {
        const response = await fetch(`${BACKEND_URL}/api/market-data/${symbol}`);
        const data = await response.json();
        
        if (!data.error && data.analysis) {
          const marketAnalysis = {
            symbol: data.symbol,
            current_price: data.current_price,
            trend_signal: data.analysis.signal,
            confidence: data.analysis.confidence,
            rsi: data.analysis.rsi,
            macd: data.analysis.macd,
            ema_12: data.analysis.ema_12,
            ema_26: data.analysis.ema_26,
            volume_analysis: data.analysis.volume_analysis,
            timestamp: data.timestamp || new Date().toISOString()
          };
          
          setMarketData(prev => ({
            ...prev,
            [symbol]: marketAnalysis
          }));
          setLastUpdate(new Date());
        }
      }
    } catch (error) {
      console.error('Failed to fetch market data:', error);
    }
  };

  const fetchRecentSignals = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/signals`);
      const data = await response.json();
      setSignals(data);
    } catch (error) {
      console.error('Failed to fetch signals:', error);
    }
  };

  const fetchSignalsWithTracking = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/signals-with-tracking`);
      const data = await response.json();
      setSignalsWithTracking(data);
    } catch (error) {
      console.error('Failed to fetch signals with tracking:', error);
    }
  };

  const fetchTradingStats = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/trading-stats`);
      const data = await response.json();
      setTradingStats(data);
    } catch (error) {
      console.error('Failed to fetch trading stats:', error);
    }
  };

  const trackSignal = async (signalId, result) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/signals/${signalId}/track?result=${result}`, {
        method: 'POST'
      });
      
      if (response.ok) {
        // Refresh data
        await fetchSignalsWithTracking();
        await fetchTradingStats();
      }
    } catch (error) {
      console.error('Failed to track signal:', error);
    }
  };

  const showNotification = (signal) => {
    if (Notification.permission === 'granted') {
      new Notification(`${signal.symbol} - ${signal.signal_type}`, {
        body: `Confiança: ${signal.confidence.toFixed(1)}% - Preço: $${signal.price}`,
        icon: signal.signal_type === 'STRONG_BUY' ? '🟢' : '🔴'
      });
    }
  };

  const requestNotificationPermission = () => {
    if ('Notification' in window) {
      Notification.requestPermission();
    }
  };

  const formatPrice = (price) => {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(price);
  };

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    return date.toLocaleString('pt-BR', {
      timeZone: 'America/Sao_Paulo',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      day: '2-digit',
      month: '2-digit'
    });
  };

  const getSignalColor = (signal) => {
    if (signal === 'STRONG_BUY') return 'bg-green-500';
    if (signal === 'STRONG_SELL') return 'bg-red-500';
    return 'bg-gray-500';
  };

  const getSignalIcon = (signal) => {
    if (signal === 'STRONG_BUY') return <TrendingUp className="w-4 h-4" />;
    if (signal === 'STRONG_SELL') return <TrendingDown className="w-4 h-4" />;
    return <Activity className="w-4 h-4" />;
  };

  const getConfidenceColor = (confidence) => {
    if (confidence >= 80) return 'text-green-600';
    if (confidence >= 70) return 'text-yellow-600';
    return 'text-red-600';
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900">
      {/* Header */}
      <header className="bg-black/20 backdrop-blur-lg border-b border-white/10">
        <div className="container mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="p-2 bg-purple-600/20 rounded-lg">
                <BarChart3 className="w-8 h-8 text-purple-400" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-white">CryptoSignal AI</h1>
                <p className="text-purple-300 text-sm">Análise de Tendências em Tempo Real</p>
              </div>
            </div>
            
            <div className="flex items-center space-x-4">
              <Badge variant={isConnected ? "default" : "destructive"} className="text-xs">
                {isConnected ? 'Conectado' : 'Desconectado'}
              </Badge>
              <Button 
                onClick={requestNotificationPermission}
                variant="outline" 
                size="sm"
                className="border-purple-400/30 text-purple-300 hover:bg-purple-600/20"
              >
                <Zap className="w-4 h-4 mr-2" />
                Ativar Alertas
              </Button>
            </div>
          </div>
        </div>
      </header>

      <div className="container mx-auto px-6 py-8">
        {/* Market Overview with TradingView Charts */}
        <div className="grid md:grid-cols-2 gap-6 mb-8">
          {['BTCUSDT', 'ETHUSDT'].map(symbol => {
            const data = marketData[symbol];
            const tradingViewSymbol = symbol === 'BTCUSDT' ? 'BINANCE:BTCUSDT' : 'BINANCE:ETHUSDT';
            
            return (
              <Card key={symbol} className="bg-black/40 backdrop-blur-lg border-white/10 text-white">
                <CardHeader className="pb-4">
                  <CardTitle className="flex items-center justify-between">
                    <span className="text-xl font-bold">{symbol.replace('USDT', '/USDT')}</span>
                    {data?.trend_signal && (
                      <Badge className={`${getSignalColor(data.trend_signal)} text-white`}>
                        {getSignalIcon(data.trend_signal)}
                        <span className="ml-1">{data.trend_signal}</span>
                      </Badge>
                    )}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {/* TradingView Chart */}
                  <div className="mb-4">
                    <div 
                      className="tradingview-widget-container bg-black/20 rounded-lg overflow-hidden"
                      style={{ height: '300px' }}
                    >
                      <div 
                        className="tradingview-widget"
                        dangerouslySetInnerHTML={{
                          __html: `
                            <div class="tradingview-widget-container__widget"></div>
                            <script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
                            {
                              "autosize": true,
                              "symbol": "${tradingViewSymbol}",
                              "interval": "1",
                              "timezone": "America/Sao_Paulo",
                              "theme": "dark",
                              "style": "1",
                              "locale": "pt_BR",
                              "enable_publishing": false,
                              "hide_top_toolbar": true,
                              "hide_legend": true,
                              "save_image": false,
                              "container_id": "tradingview_${symbol.toLowerCase()}"
                            }
                            </script>
                          `
                        }}
                      />
                    </div>
                  </div>
                  
                  {data ? (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <span className="text-gray-300">Preço Atual (Dados Reais)</span>
                        <span className="text-2xl font-bold text-green-400">
                          {formatPrice(data.current_price)}
                        </span>
                      </div>
                      
                      <div className="grid grid-cols-2 gap-4 text-sm">
                        <div className="bg-white/5 p-3 rounded-lg">
                          <span className="text-gray-400 block">RSI</span>
                          <div className={`font-mono text-lg ${
                            data.rsi > 70 ? 'text-red-400' : 
                            data.rsi < 30 ? 'text-green-400' : 'text-yellow-400'
                          }`}>
                            {data.rsi.toFixed(1)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg">
                          <span className="text-gray-400 block">MACD</span>
                          <div className={`font-mono text-lg ${
                            data.macd > 0 ? 'text-green-400' : 'text-red-400'
                          }`}>
                            {data.macd.toFixed(4)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg">
                          <span className="text-gray-400 block">EMA 12</span>
                          <div className="font-mono text-purple-300">
                            {formatPrice(data.ema_12)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg">
                          <span className="text-gray-400 block">Volume</span>
                          <div className={`font-mono ${
                            data.volume_analysis === 'HIGH' ? 'text-orange-400' : 
                            data.volume_analysis === 'LOW' ? 'text-blue-400' : 'text-gray-300'
                          }`}>
                            {data.volume_analysis}
                          </div>
                        </div>
                      </div>
                      
                      {data.trend_signal && (
                        <div className="mt-4 p-3 bg-gradient-to-r from-green-900/20 to-red-900/20 rounded-lg border border-white/20">
                          <div className="flex justify-between items-center mb-2">
                            <span className="text-gray-300">🤖 Análise IA</span>
                            <span className={`font-bold ${getConfidenceColor(data.confidence)}`}>
                              {data.confidence.toFixed(1)}% confiança
                            </span>
                          </div>
                          <div className="text-sm text-gray-300">
                            <strong>{data.trend_signal === 'STRONG_BUY' ? '🚀 COMPRA FORTE' : '📉 VENDA FORTE'}</strong>
                          </div>
                          <div className="text-xs text-gray-400 mt-1">
                            Última análise: {formatTime(data.timestamp)}
                          </div>
                        </div>
                      )}
                      
                      {!data.trend_signal && (
                        <div className="mt-4 p-3 bg-white/5 rounded-lg border border-white/10">
                          <div className="text-center text-gray-400">
                            <span className="text-sm">🔍 Analisando tendências...</span>
                            <div className="text-xs mt-1">
                              RSI: {data.rsi.toFixed(1)} | MACD: {data.macd.toFixed(3)}
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-center text-gray-400 py-8">
                      <Activity className="w-8 h-8 mx-auto mb-2 animate-pulse" />
                      <p>Carregando dados...</p>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* Trading Statistics */}
        {tradingStats && (
          <Card className="bg-black/40 backdrop-blur-lg border-white/10 text-white mb-6">
            <CardHeader>
              <CardTitle className="flex items-center">
                <BarChart3 className="w-5 h-5 mr-2 text-green-400" />
                Estatísticas de Performance
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-2xl font-bold text-blue-400">{tradingStats.total_signals}</div>
                  <div className="text-sm text-gray-400">Total de Sinais</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-2xl font-bold text-green-400">{tradingStats.wins}</div>
                  <div className="text-sm text-gray-400">Wins</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-2xl font-bold text-red-400">{tradingStats.losses}</div>
                  <div className="text-sm text-gray-400">Losses</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-2xl font-bold text-yellow-400">{tradingStats.pending}</div>
                  <div className="text-sm text-gray-400">Pendentes</div>
                </div>
                <div className="text-center p-3 bg-gradient-to-r from-green-900/20 to-red-900/20 rounded-lg border border-white/20">
                  <div className={`text-2xl font-bold ${tradingStats.win_rate >= 60 ? 'text-green-400' : tradingStats.win_rate >= 40 ? 'text-yellow-400' : 'text-red-400'}`}>
                    {tradingStats.win_rate.toFixed(1)}%
                  </div>
                  <div className="text-sm text-gray-400">Assertividade</div>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Signals with Tracking */}
        <Card className="bg-black/40 backdrop-blur-lg border-white/10 text-white">
          <CardHeader>
            <CardTitle className="flex items-center">
              <Zap className="w-5 h-5 mr-2 text-yellow-400" />
              Histórico de Sinais
              <Badge variant="outline" className="ml-2 border-purple-400/30 text-purple-300">
                {signalsWithTracking.length}
              </Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            {signalsWithTracking.length > 0 ? (
              <div className="space-y-3 max-h-96 overflow-y-auto">
                {signalsWithTracking.map((item, index) => (
                  <div 
                    key={item.signal.id} 
                    className="flex items-center justify-between p-4 rounded-lg bg-white/5 border border-white/10 hover:bg-white/10 transition-colors"
                  >
                    <div className="flex items-center space-x-4 flex-1">
                      <Badge className={`${getSignalColor(item.signal.signal_type)} text-white`}>
                        {getSignalIcon(item.signal.signal_type)}
                      </Badge>
                      <div className="flex-1">
                        <div className="flex items-center space-x-2">
                          <span className="font-bold text-white">{item.signal.symbol}</span>
                          <span className="text-green-400 font-mono">
                            {formatPrice(item.signal.price)}
                          </span>
                        </div>
                        <div className="text-sm text-gray-400">
                          {formatTime(item.signal.timestamp)} • {item.signal.confidence.toFixed(1)}% confiança
                        </div>
                      </div>
                    </div>
                    
                    <div className="flex items-center space-x-2">
                      {item.tracking === 'PENDING' ? (
                        <div className="flex space-x-1">
                          <button
                            onClick={() => trackSignal(item.signal.id, 'WIN')}
                            className="px-3 py-1 bg-green-600 hover:bg-green-700 text-white text-xs rounded transition-colors"
                          >
                            WIN
                          </button>
                          <button
                            onClick={() => trackSignal(item.signal.id, 'LOSS')}
                            className="px-3 py-1 bg-red-600 hover:bg-red-700 text-white text-xs rounded transition-colors"
                          >
                            LOSS
                          </button>
                        </div>
                      ) : (
                        <Badge 
                          variant="outline" 
                          className={`${
                            item.tracking === 'WIN' 
                              ? 'border-green-400 text-green-400' 
                              : 'border-red-400 text-red-400'
                          }`}
                        >
                          {item.tracking}
                        </Badge>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center text-gray-400 py-8">
                <TrendingUp className="w-8 h-8 mx-auto mb-2" />
                <p>Aguardando sinais fortes...</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Footer */}
        <div className="text-center mt-8 text-gray-400 text-sm">
          <p>
            {lastUpdate && `Última atualização: ${formatTime(lastUpdate)}`}
          </p>
          <p className="mt-2">
            ⚠️ Este sistema é apenas para fins educacionais. Não é aconselhamento financeiro.
          </p>
        </div>
      </div>
    </div>
  );
}

export default App;