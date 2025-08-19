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
  const [isLoading, setIsLoading] = useState(false);
  const [connectionErrors, setConnectionErrors] = useState(0);
  const [lastSuccessfulUpdate, setLastSuccessfulUpdate] = useState(null);
  const [systemHealth, setSystemHealth] = useState(null);
  const [backtestResults, setBacktestResults] = useState({});
  const [showBacktest, setShowBacktest] = useState(false);
  const wsRef = useRef(null);

  useEffect(() => {
    connectWebSocket();
    fetchRecentSignals();
    fetchSignalsWithTracking();
    fetchTradingStats();
    fetchMarketData();
    fetchSystemHealth(); // Add system health monitoring
    
    // Smart interval with error handling
    const interval = setInterval(() => {
      if (connectionErrors < 5) { // Only fetch if errors are manageable
        fetchMarketData();
        fetchSignalsWithTracking();
        fetchTradingStats();
        fetchSystemHealth();
      } else {
        console.warn('Too many connection errors, pausing automatic updates');
      }
    }, 30000);
    
    // Reset connection errors periodically
    const errorResetInterval = setInterval(() => {
      if (connectionErrors > 0) {
        setConnectionErrors(prev => Math.max(0, prev - 1));
      }
    }, 60000); // Reset one error per minute
    
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
      clearInterval(interval);
      clearInterval(errorResetInterval);
    };
  }, [connectionErrors]);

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
    if (isLoading) return; // Prevent concurrent requests
    
    setIsLoading(true);
    try {
      const symbols = ['BTCUSDT', 'ETHUSDT'];
      for (const symbol of symbols) {
        const response = await fetch(`${BACKEND_URL}/api/market-data/${symbol}`, {
          timeout: 10000, // 10 second timeout
        });
        
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        if (!data.error && data.analysis) {
          const marketAnalysis = {
            symbol: data.symbol,
            current_price: data.current_price,
            trend_signal: data.analysis.signal,
            confidence: data.analysis.confidence,
            rsi: data.analysis.rsi_14,
            macd: data.analysis.macd,
            ema_9: data.analysis.ema_9,
            ema_21: data.analysis.ema_21,
            volume_analysis: data.analysis.volume_analysis,
            timestamp: data.timestamp || new Date().toISOString()
          };
          
          setMarketData(prev => ({
            ...prev,
            [symbol]: marketAnalysis
          }));
          setLastUpdate(new Date());
          setLastSuccessfulUpdate(new Date());
          setConnectionErrors(0); // Reset error count on success
        }
      }
    } catch (error) {
      console.error('Failed to fetch market data:', error);
      setConnectionErrors(prev => prev + 1);
    } finally {
      setIsLoading(false);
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
      const response = await fetch(`${BACKEND_URL}/api/signals-with-tracking`, {
        timeout: 10000,
      });
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      
      const data = await response.json();
      setSignalsWithTracking(data);
      setConnectionErrors(0);
    } catch (error) {
      console.error('Failed to fetch signals with tracking:', error);
      setConnectionErrors(prev => prev + 1);
    }
  };

  const fetchTradingStats = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/trading-stats`, {
        timeout: 10000,
      });
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      
      const data = await response.json();
      setTradingStats(data);
      setConnectionErrors(0);
    } catch (error) {
      console.error('Failed to fetch trading stats:', error);
      setConnectionErrors(prev => prev + 1);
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

  const fetchSystemHealth = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/system-health`, {
        timeout: 10000,
      });
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      
      const data = await response.json();
      setSystemHealth(data);
    } catch (error) {
      console.error('Failed to fetch system health:', error);
    }
  };

  const runBacktest = async (symbol, days = 30) => {
    try {
      setIsLoading(true);
      const response = await fetch(`${BACKEND_URL}/api/backtest/${symbol}?days=${days}`, {
        timeout: 30000, // Longer timeout for backtesting
      });
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      
      const data = await response.json();
      setBacktestResults(prev => ({
        ...prev,
        [symbol]: data
      }));
    } catch (error) {
      console.error('Failed to run backtest:', error);
    } finally {
      setIsLoading(false);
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
    if (signal === 'STRONG_BUY' || signal === 'BUY') return 'bg-green-500';
    if (signal === 'STRONG_SELL' || signal === 'SELL') return 'bg-red-500';
    return 'bg-gray-500';
  };

  const getSignalIcon = (signal) => {
    if (signal === 'STRONG_BUY' || signal === 'BUY') return <TrendingUp className="w-4 h-4" />;
    if (signal === 'STRONG_SELL' || signal === 'SELL') return <TrendingDown className="w-4 h-4" />;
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
              <div className="flex items-center space-x-2">
                <Badge variant={isConnected ? "default" : "destructive"} className="text-xs">
                  {isConnected ? 'Conectado' : 'Desconectado'}
                </Badge>
                {systemHealth && (
                  <Badge 
                    variant={systemHealth.status === 'HEALTHY' ? "default" : systemHealth.status === 'WARNING' ? "secondary" : "destructive"} 
                    className="text-xs"
                  >
                    {systemHealth.status === 'HEALTHY' ? '🟢 24/7 Ativo' : 
                     systemHealth.status === 'WARNING' ? '🟡 Atenção' : 
                     '🔴 Crítico'}
                  </Badge>
                )}

                {connectionErrors > 0 && (
                  <Badge variant="outline" className="text-xs border-yellow-400 text-yellow-400">
                    {connectionErrors} erros
                  </Badge>
                )}
                {isLoading && (
                  <Badge variant="outline" className="text-xs border-blue-400 text-blue-400">
                    Carregando...
                  </Badge>
                )}
              </div>
              <div className="flex space-x-2">
                <Button 
                  onClick={() => setShowBacktest(!showBacktest)}
                  variant="outline" 
                  size="sm"
                  className="border-green-400/30 text-green-300 hover:bg-green-600/20"
                >
                  <BarChart3 className="w-4 h-4 mr-2" />
                  Backtesting
                </Button>
                <Button 
                  onClick={requestNotificationPermission}
                  variant="outline" 
                  size="sm"
                  className="border-purple-400/30 text-purple-300 hover:bg-purple-600/20"
                >
                  <Zap className="w-4 h-4 mr-2" />
                  IA 24/7
                </Button>
              </div>
            </div>
          </div>
        </div>
      </header>

      <div className="container mx-auto px-6 py-8">
        {/* System Health Dashboard - 24/7 */}
        {systemHealth && (
          <Card className="bg-black/40 backdrop-blur-lg border-white/10 text-white mb-6">
            <CardHeader>
              <CardTitle className="flex items-center">
                <Activity className="w-5 h-5 mr-2 text-green-400" />
                Sistema 24/7 - Monitoramento
                <Badge 
                  variant={systemHealth.status === 'HEALTHY' ? "default" : "destructive"} 
                  className="ml-2"
                >
                  {systemHealth.status}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-xl font-bold text-green-400">
                    {systemHealth.uptime_hours.toFixed(1)}h
                  </div>
                  <div className="text-sm text-gray-400">Uptime</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-xl font-bold text-blue-400">
                    {systemHealth.btc_data_points}
                  </div>
                  <div className="text-sm text-gray-400">BTC Dados</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className="text-xl font-bold text-purple-400">
                    {systemHealth.eth_data_points}
                  </div>
                  <div className="text-sm text-gray-400">ETH Dados</div>
                </div>
                <div className="text-center p-3 bg-white/5 rounded-lg">
                  <div className={`text-xl font-bold ${
                    Math.max(systemHealth.btc_last_update_minutes_ago, systemHealth.eth_last_update_minutes_ago) < 2 
                      ? 'text-green-400' 
                      : Math.max(systemHealth.btc_last_update_minutes_ago, systemHealth.eth_last_update_minutes_ago) < 5 
                      ? 'text-yellow-400' 
                      : 'text-red-400'
                  }`}>
                    {Math.max(systemHealth.btc_last_update_minutes_ago, systemHealth.eth_last_update_minutes_ago).toFixed(1)}m
                  </div>
                  <div className="text-sm text-gray-400">Última Atualização</div>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Backtesting Section */}
        {showBacktest && (
          <Card className="bg-black/40 backdrop-blur-lg border-white/10 text-white mb-6">
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <div className="flex items-center">
                  <BarChart3 className="w-5 h-5 mr-2 text-green-400" />
                  Backtesting Profissional
                </div>
                <div className="flex space-x-2">
                  <Button 
                    onClick={() => runBacktest('BTCUSDT', 30)}
                    disabled={isLoading}
                    variant="outline" 
                    size="sm"
                    className="border-orange-400/30 text-orange-300"
                  >
                    BTC 30D
                  </Button>
                  <Button 
                    onClick={() => runBacktest('ETHUSDT', 30)}
                    disabled={isLoading}
                    variant="outline" 
                    size="sm"
                    className="border-blue-400/30 text-blue-300"
                  >
                    ETH 30D
                  </Button>
                </div>
              </CardTitle>
            </CardHeader>
            <CardContent>
              {Object.keys(backtestResults).length > 0 ? (
                <div className="grid md:grid-cols-2 gap-6">
                  {Object.entries(backtestResults).map(([symbol, results]) => (
                    <div key={symbol} className="space-y-4">
                      <h3 className="text-lg font-bold text-white">{symbol}</h3>
                      {results.backtest_result ? (
                        <div className="grid grid-cols-2 gap-3 text-sm">
                          <div className="bg-white/5 p-3 rounded-lg">
                            <span className="text-gray-400 block">Win Rate</span>
                            <div className={`font-bold text-lg ${
                              results.backtest_result.win_rate >= 60 ? 'text-green-400' : 
                              results.backtest_result.win_rate >= 40 ? 'text-yellow-400' : 'text-red-400'
                            }`}>
                              {results.backtest_result.win_rate.toFixed(1)}%
                            </div>
                          </div>
                          <div className="bg-white/5 p-3 rounded-lg">
                            <span className="text-gray-400 block">Total Return</span>
                            <div className={`font-bold text-lg ${
                              results.backtest_result.total_return > 0 ? 'text-green-400' : 'text-red-400'
                            }`}>
                              {results.backtest_result.total_return.toFixed(2)}%
                            </div>
                          </div>
                          <div className="bg-white/5 p-3 rounded-lg">
                            <span className="text-gray-400 block">Trades</span>
                            <div className="font-bold text-lg text-blue-400">
                              {results.backtest_result.total_trades}
                            </div>
                          </div>
                          <div className="bg-white/5 p-3 rounded-lg">
                            <span className="text-gray-400 block">Sharpe Ratio</span>
                            <div className="font-bold text-lg text-purple-400">
                              {results.backtest_result.sharpe_ratio.toFixed(2)}
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="text-center text-gray-400 py-4">
                          Erro no backtesting
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center text-gray-400 py-8">
                  <BarChart3 className="w-12 h-12 mx-auto mb-4 opacity-50" />
                  <p>Clique nos botões acima para executar backtesting</p>
                  <p className="text-sm mt-2">Análise histórica de 30 dias da estratégia IA</p>
                </div>
              )}
            </CardContent>
          </Card>
        )}
        {/* Market Overview - Clean Layout */}
        <div className="grid md:grid-cols-2 gap-6 mb-8">
          {['BTCUSDT', 'ETHUSDT'].map(symbol => {
            const data = marketData[symbol];
            
            return (
              <Card key={symbol} className="bg-black/40 backdrop-blur-lg border-white/10 text-white">
                <CardHeader className="pb-4">
                <CardTitle className="flex items-center justify-between">
                    <span className="text-xl font-bold">{symbol.replace('USDT', '/USDT')}</span>
                    {data?.trend_signal && (
                      <Badge className={`${getSignalColor(data.trend_signal)} text-white animate-pulse`}>
                        {getSignalIcon(data.trend_signal)}
                        <span className="ml-1">{data.trend_signal}</span>
                      </Badge>
                    )}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {data ? (
                    <div className="space-y-4">
                      {/* Price Display */}
                      <div className="text-center p-4 bg-gradient-to-r from-green-900/20 to-blue-900/20 rounded-lg">
                        <div className="text-sm text-gray-400 mb-1">Preço Atual (Dados Reais)</div>
                        <div className="text-3xl font-bold text-green-400">
                          {formatPrice(data.current_price)}
                        </div>
                      </div>
                      
                      {/* Strategy Indicators - EMA 9/21 Focus */}
                      <div className="grid grid-cols-2 gap-3 text-sm">
                        <div className="bg-white/5 p-3 rounded-lg border-l-4 border-blue-500">
                          <span className="text-gray-400 block">EMA 9</span>
                          <div className="font-mono text-lg text-blue-400">
                            {formatPrice(data.ema_9)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg border-l-4 border-purple-500">
                          <span className="text-gray-400 block">EMA 21</span>
                          <div className="font-mono text-lg text-purple-400">
                            {formatPrice(data.ema_21)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg border-l-4 border-yellow-500">
                          <span className="text-gray-400 block">MACD</span>
                          <div className={`font-mono text-lg ${
                            data.macd > 0 ? 'text-green-400' : 'text-red-400'
                          }`}>
                            {data.macd.toFixed(4)}
                          </div>
                        </div>
                        <div className="bg-white/5 p-3 rounded-lg border-l-4 border-orange-500">
                          <span className="text-gray-400 block">RSI</span>
                          <div className={`font-mono text-lg ${
                            data.rsi > 70 ? 'text-red-400' : 
                            data.rsi < 30 ? 'text-green-400' : 'text-yellow-400'
                          }`}>
                            {data.rsi.toFixed(1)}
                          </div>
                        </div>
                      </div>

                      {/* Strategy Status - AI Prediction */}
                      <div className="p-3 bg-gradient-to-r from-purple-900/30 to-blue-900/30 rounded-lg border border-purple-400/30">
                        <div className="text-sm text-purple-200 mb-2">
                          <strong>🤖 IA Preditiva - Próximo Candle</strong>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <div className="flex justify-between">
                            <span>Predição:</span>
                            <span className={`font-bold ${
                              data.ema_9 > data.ema_21 ? 'text-green-400' : 'text-red-400'
                            }`}>
                              {data.ema_9 > data.ema_21 ? '↗ UP' : '↘ DOWN'}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span>Volume:</span>
                            <span className={`font-bold ${
                              data.volume_analysis === 'HIGH' ? 'text-orange-400' : 
                              data.volume_analysis === 'LOW' ? 'text-blue-400' : 'text-gray-300'
                            }`}>
                              {data.volume_analysis}
                            </span>
                          </div>
                        </div>
                        <div className="mt-2 text-center">
                          <div className="text-xs text-purple-300">
                            Analisando candle atual para prever próximo M1
                          </div>
                        </div>
                      </div>
                      
                      {/* Signal or Analysis Status */}
                      {data.trend_signal ? (
                        <div className="p-4 bg-gradient-to-r from-green-900/30 to-red-900/30 rounded-lg border-2 border-white/30">
                          <div className="flex justify-between items-center mb-2">
                            <span className="text-white font-bold">🚨 PREDIÇÃO IA</span>
                            <span className={`font-bold text-xl ${getConfidenceColor(data.confidence)}`}>
                              {data.confidence.toFixed(1)}%
                            </span>
                          </div>
                          <div className="text-center">
                            <div className={`text-xl font-bold ${
                              data.trend_signal === 'STRONG_BUY' ? 'text-green-400' : 'text-red-400'
                            }`}>
                              {data.trend_signal === 'STRONG_BUY' ? '📈 PRÓXIMO CANDLE ↗' : '📉 PRÓXIMO CANDLE ↘'}
                            </div>
                            <div className="text-xs text-gray-300 mt-2">
                              ⏰ Sinal para próximo M1 • Analisado: {formatTime(data.timestamp)}
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="p-3 bg-white/5 rounded-lg border border-white/10">
                          <div className="text-center text-gray-400">
                            <span className="text-sm">🔍 IA analisando padrões...</span>
                            <div className="text-xs mt-1">
                              Aguardando condições preditivas ideais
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