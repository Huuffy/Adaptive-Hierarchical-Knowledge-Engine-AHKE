/**
 * Curiosity Engine - Roadmap Loading Screen
 *
 * Full animated "Creating Your Personalized Roadmap" screen
 * shown during pipeline execution. Shows animated counters
 * and stage progress with a premium feel.
 */

import { useState, useEffect, useRef } from 'react';
import { Search, FileText, Brain, Network, Sparkles, CheckCircle2 } from 'lucide-react';
import type { PipelineStage, PipelineStats } from '../types';

interface Props {
    topic: string;
    stage: PipelineStage;
    progressPct: number;
    message: string;
    stats?: PipelineStats;
}

const STAGES: { key: PipelineStage; label: string; icon: React.ReactNode }[] = [
    { key: 'scraping', label: 'Scanning sources across the web', icon: <Search size={16} /> },
    { key: 'preprocessing', label: 'Extracting content from pages', icon: <FileText size={16} /> },
    { key: 'chunking', label: 'Breaking down into knowledge chunks', icon: <FileText size={16} /> },
    { key: 'extracting', label: 'AI deep-reading each chunk (this takes a while)', icon: <Brain size={16} /> },
    { key: 'consolidating', label: 'Building 50+ concept hierarchy', icon: <Network size={16} /> },
    { key: 'building_graph', label: 'Building your knowledge tree', icon: <Network size={16} /> },
    { key: 'planning', label: 'Creating your interview roadmap', icon: <Sparkles size={16} /> },
];

function getStageIndex(stage: PipelineStage): number {
    const idx = STAGES.findIndex((s) => s.key === stage);
    return idx >= 0 ? idx : 0;
}

function AnimatedCounter({ target, duration = 2000, suffix = '' }: { target: number; duration?: number; suffix?: string }) {
    const [count, setCount] = useState(0);
    const prevTarget = useRef(0);

    useEffect(() => {
        if (target <= 0) return;
        const start = prevTarget.current;
        const diff = target - start;
        if (diff <= 0) return;

        const startTime = Date.now();
        const timer = setInterval(() => {
            const elapsed = Date.now() - startTime;
            const progress = Math.min(elapsed / duration, 1);
            // Ease out cubic
            const eased = 1 - Math.pow(1 - progress, 3);
            setCount(Math.floor(start + diff * eased));
            if (progress >= 1) {
                clearInterval(timer);
                setCount(target);
                prevTarget.current = target;
            }
        }, 16);

        return () => clearInterval(timer);
    }, [target, duration]);

    return <span className="counter-value">{count.toLocaleString()}{suffix}</span>;
}

export default function RoadmapLoading({ topic, stage, progressPct, message, stats }: Props) {
    const currentStageIdx = getStageIndex(stage);
    const pagesScraped = stats?.pages_scraped || 0;
    const conceptsExtracted = stats?.concepts_extracted || stats?.raw_concepts || 0;
    const chunksCreated = stats?.chunks_created || 0;
    const chunksProcessed = (stats as Record<string, number>)?.chunks_processed || 0;
    const chunksTotal = (stats as Record<string, number>)?.chunks_total || 0;

    return (
        <div className="roadmap-loading">
            <div className="roadmap-inner">
                {/* Pulsing brain icon */}
                <div className="roadmap-icon-wrapper">
                    <div className="roadmap-icon-pulse" />
                    <Brain className="roadmap-icon" size={48} />
                </div>

                <h1 className="roadmap-title">Creating Your Roadmap</h1>
                <p className="roadmap-topic">{topic}</p>

                {/* Animated counters */}
                <div className="roadmap-counters">
                    <div className="counter-card">
                        <Search size={18} className="counter-icon" />
                        <AnimatedCounter target={pagesScraped} />
                        <span className="counter-label">Sources Analyzed</span>
                    </div>
                    <div className="counter-card">
                        <FileText size={18} className="counter-icon" />
                        <AnimatedCounter target={chunksCreated} />
                        <span className="counter-label">Knowledge Chunks</span>
                    </div>
                    <div className="counter-card">
                        <Brain size={18} className="counter-icon" />
                        <AnimatedCounter target={conceptsExtracted} />
                        <span className="counter-label">Concepts Found</span>
                    </div>
                </div>

                {/* Chunk-by-chunk progress during extraction */}
                {stage === 'extracting' && chunksTotal > 0 && (
                    <div className="roadmap-chunk-progress">
                        <span>Reading chunk {chunksProcessed} of {chunksTotal}</span>
                        <div className="roadmap-chunk-bar">
                            <div
                                className="roadmap-chunk-fill"
                                style={{ width: `${(chunksProcessed / chunksTotal) * 100}%` }}
                            />
                        </div>
                    </div>
                )}

                {/* Progress bar */}
                <div className="roadmap-progress">
                    <div className="roadmap-progress-bar">
                        <div
                            className="roadmap-progress-fill"
                            style={{ width: `${progressPct}%` }}
                        />
                    </div>
                    <span className="roadmap-progress-pct">{Math.round(progressPct)}%</span>
                </div>

                {/* Stage checklist */}
                <div className="roadmap-stages">
                    {STAGES.map((s, i) => {
                        const isDone = i < currentStageIdx;
                        const isActive = i === currentStageIdx;
                        return (
                            <div
                                key={s.key}
                                className={`roadmap-stage ${isDone ? 'stage-done' : ''} ${isActive ? 'stage-active' : ''}`}
                            >
                                <div className="stage-icon-wrapper">
                                    {isDone ? (
                                        <CheckCircle2 size={16} className="stage-check" />
                                    ) : isActive ? (
                                        <div className="stage-spinner" />
                                    ) : (
                                        <div className="stage-dot" />
                                    )}
                                </div>
                                <span className="stage-label">{s.label}</span>
                            </div>
                        );
                    })}
                </div>

                <p className="roadmap-message">{message}</p>
            </div>
        </div>
    );
}
