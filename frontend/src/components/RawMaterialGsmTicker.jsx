import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Layers, ArrowRight, X } from 'lucide-react';
import { API_BASE_URL } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { CACHE_KEYS, getCachedData, setCachedData } from '../utils/swrCache';

const formatPrice = (value) => {
  const num = parseFloat(value);
  if (!Number.isFinite(num) || num <= 0) return null;
  return `₹${num.toLocaleString('en-IN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })}`;
};

const TickerSegment = ({ items, t, ariaHidden = false }) => (
  <div
    className="flex items-center gap-3 pr-6 shrink-0"
    aria-hidden={ariaHidden}
  >
    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-300 whitespace-nowrap">
      <Layers className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
      <span>{t('rawMaterialGsmRateMsg')}:</span>
    </span>

    {items.map((item) => {
      const formatted = formatPrice(item.price);
      return (
        <Link
          key={`${ariaHidden ? 'dup' : 'main'}-${item.gsm}`}
          to="/raw-materials"
          tabIndex={ariaHidden ? -1 : undefined}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-800/90 hover:bg-emerald-900/70 border border-emerald-500/30 hover:border-emerald-400/60 transition-colors whitespace-nowrap"
        >
          <span className="text-[11px] font-black text-indigo-300">
            {item.gsm_display || `${item.gsm} GSM`}
          </span>
          <span className="text-slate-500 text-xs">•</span>
          <span className="text-xs font-black text-emerald-300">
            {formatted || t('priceUnavailable')}
          </span>
        </Link>
      );
    })}

    <Link
      to="/raw-materials"
      tabIndex={ariaHidden ? -1 : undefined}
      className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-300 hover:text-amber-200 underline-offset-2 hover:underline whitespace-nowrap"
    >
      <span>{t('tapToExploreRawMaterials')}</span>
      <ArrowRight className="w-3 h-3 shrink-0" />
    </Link>

    <span className="text-emerald-500/50 text-xs select-none px-1">★</span>
  </div>
);

const RawMaterialGsmTicker = () => {
  const { t } = useLanguage();
  const [gsmPrices, setGsmPrices] = useState(() => {
    const cached = getCachedData(CACHE_KEYS.PUBLIC_GSM_PRICES);
    return Array.isArray(cached) ? cached : [];
  });
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    let isMounted = true;

    const fetchGsmRates = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/gsm-prices/`);
        if (!res.ok) return;
        const data = await res.json();
        if (isMounted && Array.isArray(data)) {
          setGsmPrices(data);
          setCachedData(CACHE_KEYS.PUBLIC_GSM_PRICES, data);
        }
      } catch (err) {
        console.error('Error loading GSM ticker rates:', err);
      }
    };

    fetchGsmRates();
    return () => {
      isMounted = false;
    };
  }, []);

  if (dismissed || !Array.isArray(gsmPrices) || gsmPrices.length === 0) {
    return null;
  }

  const sortedItems = [...gsmPrices].sort((a, b) => Number(a.gsm) - Number(b.gsm));
  const pricedItems = sortedItems.filter((item) => parseFloat(item.price) > 0);
  const displayItems = pricedItems.length > 0 ? pricedItems : sortedItems;

  return (
    <div className="max-w-7xl mx-auto mb-8 animate-pop-in">
      <div
        role="region"
        aria-label={t('rawMaterialGsmRateMsg')}
        className="relative flex items-center gap-2 sm:gap-3 bg-slate-950/85 backdrop-blur-md border border-emerald-400/35 rounded-2xl px-3 py-2 shadow-lg shadow-emerald-950/40"
      >
        {/* Live Pop Badge */}
        <Link
          to="/raw-materials"
          className="inline-flex items-center gap-2 px-2.5 py-1 rounded-xl bg-emerald-500/15 border border-emerald-400/40 text-emerald-300 shrink-0 hover:bg-emerald-500/25 transition-colors"
        >
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400"></span>
          </span>
          <span className="text-[10px] sm:text-xs font-black uppercase tracking-wider whitespace-nowrap">
            {t('liveGsmRates')}
          </span>
        </Link>

        {/* Left-to-Right Moving Ticker Viewport */}
        <div className="flex-1 min-w-0 overflow-hidden marquee-pause-on-hover">
          <div className="animate-marquee-ltr">
            <TickerSegment items={displayItems} t={t} />
            <TickerSegment items={displayItems} t={t} ariaHidden />
          </div>
        </div>

        {/* Dismiss Button */}
        <button
          type="button"
          onClick={() => setDismissed(true)}
          aria-label={t('close')}
          className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800/80 transition-colors shrink-0 cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
};

export default RawMaterialGsmTicker;
