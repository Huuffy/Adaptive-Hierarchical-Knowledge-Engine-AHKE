/**
 * Curiosity Engine - Chat Interface
 *
 * Main chat UI with markdown rendering, three action buttons
 * (Answer, I Don't Know, I Already Know This), pipeline polling,
 * and branch breadcrumb display.
 */

import { useState, useRef, useEffect, useCallback } from 'react';
import { Send, HelpCircle, CheckCircle, Loader2, Sparkles } from 'lucide-react';
import type { ChatMessage, PipelineStage, PipelineStats } from '../types';
import MarkdownMessage from './MarkdownMessage';
import BranchBreadcrumb from './BranchBreadcrumb';
import RoadmapLoading from './RoadmapLoading';
import {
    startSession,
    sendMessage,
    sendIDontKnow,
    sendIKnowThis,
    getSessionStatus,
    getChatHistory,
} from '../services/api';

interface Props {
    onSessionStart?: (sessionId: string, topic: string) => void;
    onGraphUpdate?: () => void;
    onNodeChange?: (nodeId: string | null) => void;
    chatRefreshTrigger?: number;
}

const STAGE_LABELS: Record<PipelineStage, string> = {
    scraping: 'Searching the web for sources...',
    preprocessing: 'Cleaning and extracting text...',
    chunking: 'Splitting into knowledge chunks...',
    extracting: 'AI is extracting concepts...',
    consolidating: 'Organizing concept hierarchy...',
    building_graph: 'Building your knowledge tree...',
    planning: 'Creating your learning path...',
    ready: 'Ready!',
    failed: 'Something went wrong.',
};

const MIN_CHARS = 50;

export default function ChatInterface({ onSessionStart, onGraphUpdate, onNodeChange, chatRefreshTrigger }: Props) {
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [input, setInput] = useState('');
    const [topic, setTopic] = useState('');
    const [sessionId, setSessionId] = useState<string | null>(null);
    const [loading, setLoading] = useState(false);
    const [isResearching, setIsResearching] = useState(false);
    const [requiresAnswer, setRequiresAnswer] = useState(false);
    const [pipelineMsg, setPipelineMsg] = useState('');
    const [pipelinePct, setPipelinePct] = useState(0);
    const [pipelineStage, setPipelineStage] = useState<PipelineStage>('scraping');
    const [pipelineStats, setPipelineStats] = useState<PipelineStats>({});
    const [currentBranch, setCurrentBranch] = useState<string[]>([]);
    const [charWarningVisible, setCharWarningVisible] = useState(false);
    const charWarningTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    };

    useEffect(scrollToBottom, [messages]);

    useEffect(() => {
        return () => {
            if (pollingRef.current) clearInterval(pollingRef.current);
        };
    }, []);

    // Refresh chat history when chatRefreshTrigger changes (e.g. after jump)
    useEffect(() => {
        if (!sessionId || !chatRefreshTrigger) return;
        (async () => {
            try {
                const history = await getChatHistory(sessionId);
                if (history.messages && history.messages.length > 0) {
                    setMessages(history.messages);
                    setRequiresAnswer(true);
                }
            } catch {
                // ignore
            }
        })();
    }, [chatRefreshTrigger, sessionId]);

    // -- Poll pipeline status --

    const startPolling = useCallback(
        (sid: string) => {
            if (pollingRef.current) clearInterval(pollingRef.current);

            pollingRef.current = setInterval(async () => {
                try {
                    const status = await getSessionStatus(sid);
                    setPipelineMsg(STAGE_LABELS[status.stage] || status.message);
                    setPipelinePct(status.progress_pct);
                    setPipelineStage(status.stage);
                    if (status.stats) setPipelineStats(status.stats);

                    if (status.stage === 'ready') {
                        clearInterval(pollingRef.current!);
                        pollingRef.current = null;
                        setIsResearching(false);

                        const history = await getChatHistory(sid);
                        if (history.messages && history.messages.length > 0) {
                            setMessages(history.messages);
                            setRequiresAnswer(true);
                        }
                        onGraphUpdate?.();
                    } else if (status.stage === 'failed') {
                        clearInterval(pollingRef.current!);
                        pollingRef.current = null;
                        setIsResearching(false);
                        setMessages((prev) => [
                            ...prev,
                            {
                                role: 'assistant',
                                content: `**Error:** ${status.message || 'Pipeline failed. Please try again.'}`,
                                timestamp: new Date().toISOString(),
                            },
                        ]);
                    }
                } catch {
                    // Ignore transient polling errors
                }
            }, 2000);
        },
        [onGraphUpdate],
    );

    // -- Start a session --

    const handleStartSession = async () => {
        if (!topic.trim()) return;
        setLoading(true);
        setIsResearching(true);
        setPipelineMsg(STAGE_LABELS.scraping);
        setPipelinePct(0);
        try {
            const res = await startSession(topic.trim());
            setSessionId(res.session_id);
            setMessages([
                {
                    role: 'assistant',
                    content: `## Researching: ${topic}\n\nScraping free sources, extracting concepts, and building your personalized knowledge hierarchy. This may take a moment...`,
                    timestamp: new Date().toISOString(),
                },
            ]);
            onSessionStart?.(res.session_id, topic);
            startPolling(res.session_id);
        } catch (err) {
            setIsResearching(false);
            setMessages([
                {
                    role: 'assistant',
                    content: `**Error:** ${err instanceof Error ? err.message : 'Failed to start session'}. Make sure the backend is running on port 8000.`,
                    timestamp: new Date().toISOString(),
                },
            ]);
        } finally {
            setLoading(false);
        }
    };

    // -- Send answer --

    const handleSendMessage = async () => {
        if (!sessionId || input.length < MIN_CHARS) return;
        const userMsg: ChatMessage = {
            role: 'user',
            content: input,
            timestamp: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, userMsg]);
        setInput('');
        setLoading(true);
        setRequiresAnswer(false);

        try {
            const res = await sendMessage(sessionId, input);
            const assistantMsgs = res.messages.filter((m) => m.role !== 'user');
            setMessages((prev) => [...prev, ...assistantMsgs]);
            setRequiresAnswer(res.requires_answer);
            if (res.current_node_id) onNodeChange?.(res.current_node_id);
            if (res.current_branch) setCurrentBranch(res.current_branch);
            onGraphUpdate?.();
        } catch (err) {
            setMessages((prev) => [
                ...prev,
                {
                    role: 'assistant',
                    content: `**Error:** ${err instanceof Error ? err.message : 'Failed to send message'}`,
                    timestamp: new Date().toISOString(),
                },
            ]);
        } finally {
            setLoading(false);
        }
    };

    // -- I Don't Know --

    const handleIDontKnow = async () => {
        if (!sessionId) return;
        setLoading(true);
        setRequiresAnswer(false);

        const userMsg: ChatMessage = {
            role: 'user',
            content: "I don't know about this yet.",
            timestamp: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, userMsg]);

        try {
            const res = await sendIDontKnow(sessionId);
            setMessages((prev) => [...prev, ...res.messages]);
            setRequiresAnswer(res.requires_answer);
            if (res.current_node_id) onNodeChange?.(res.current_node_id);
            if (res.current_branch) setCurrentBranch(res.current_branch);
            onGraphUpdate?.();
        } catch (err) {
            setMessages((prev) => [
                ...prev,
                {
                    role: 'assistant',
                    content: `**Error:** ${err instanceof Error ? err.message : 'Failed'}`,
                    timestamp: new Date().toISOString(),
                },
            ]);
        } finally {
            setLoading(false);
        }
    };

    // -- I Already Know This --

    const handleIKnowThis = async () => {
        if (!sessionId) return;
        setLoading(true);
        setRequiresAnswer(false);

        const userMsg: ChatMessage = {
            role: 'user',
            content: 'I already know this -- skip ahead.',
            timestamp: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, userMsg]);

        try {
            const res = await sendIKnowThis(sessionId);
            setMessages((prev) => [...prev, ...res.messages]);
            setRequiresAnswer(res.requires_answer);
            if (res.current_node_id) onNodeChange?.(res.current_node_id);
            if (res.current_branch) setCurrentBranch(res.current_branch);
            onGraphUpdate?.();
        } catch (err) {
            setMessages((prev) => [
                ...prev,
                {
                    role: 'assistant',
                    content: `**Error:** ${err instanceof Error ? err.message : 'Failed'}`,
                    timestamp: new Date().toISOString(),
                },
            ]);
        } finally {
            setLoading(false);
        }
    };

    // -- Character count: show warning briefly, then fade --
    const handleInputChange = (value: string) => {
        setInput(value);

        // Clear any existing timeout
        if (charWarningTimeout.current) {
            clearTimeout(charWarningTimeout.current);
            charWarningTimeout.current = null;
        }

        if (value.length > 0 && value.length < MIN_CHARS) {
            setCharWarningVisible(true);
            // Auto-fade after 3 seconds
            charWarningTimeout.current = setTimeout(() => {
                setCharWarningVisible(false);
            }, 3000);
        } else {
            setCharWarningVisible(false);
        }
    };

    const charCount = input.length;
    const charOk = charCount >= MIN_CHARS;

    // -- Render --

    return (
        <div className="chat-container">
            {/* Topic Search Bar (shown before session starts) */}
            {!sessionId && (
                <div className="topic-search">
                    <div className="topic-search-inner">
                        <Sparkles className="topic-icon" size={28} />
                        <h1 className="topic-title">Curiosity Engine</h1>
                        <p className="topic-subtitle">
                            What do you want to learn today? Type any topic and I'll build a
                            personalized learning hierarchy -- assessing what you know and teaching what you don't.
                        </p>
                        <div className="topic-input-group">
                            <input
                                type="text"
                                id="topic-search"
                                name="topic"
                                className="topic-input"
                                placeholder='e.g. "Teach me DevOps"'
                                value={topic}
                                onChange={(e) => setTopic(e.target.value)}
                                onKeyDown={(e) => e.key === 'Enter' && handleStartSession()}
                                disabled={loading}
                            />
                            <button
                                className="topic-btn"
                                onClick={handleStartSession}
                                disabled={loading || !topic.trim()}
                            >
                                {loading ? (
                                    <Loader2 className="spin" size={20} />
                                ) : (
                                    <Send size={20} />
                                )}
                                <span>Start Learning</span>
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Messages */}
            {sessionId && (
                <>
                    {/* Roadmap loading screen */}
                    {isResearching && (
                        <RoadmapLoading
                            topic={topic}
                            stage={pipelineStage}
                            progressPct={pipelinePct}
                            message={pipelineMsg}
                            stats={pipelineStats}
                        />
                    )}

                    {/* Branch breadcrumb */}
                    {!isResearching && currentBranch.length > 0 && (
                        <BranchBreadcrumb branch={currentBranch} />
                    )}

                    {!isResearching && (
                        <div className="messages-area">
                            {messages.map((msg, i) => (
                                <div key={i} className={`message message-${msg.role}`}>
                                    <div className={`bubble bubble-${msg.role}`}>
                                        <MarkdownMessage content={msg.content} role={msg.role} />
                                    </div>
                                </div>
                            ))}
                            {loading && (
                                <div className="message message-assistant">
                                    <div className="bubble bubble-assistant typing">
                                        <span className="dot"></span>
                                        <span className="dot"></span>
                                        <span className="dot"></span>
                                    </div>
                                </div>
                            )}
                            <div ref={messagesEndRef} />
                        </div>
                    )}

                    {/* Input Area */}
                    {!isResearching && (
                        <div className="input-area">
                            {requiresAnswer && (
                                <div className="action-buttons">
                                    <button
                                        className="idk-btn"
                                        onClick={handleIDontKnow}
                                        disabled={loading}
                                    >
                                        <HelpCircle size={16} />
                                        <span>I Don't Know</span>
                                    </button>
                                    <button
                                        className="iknow-btn"
                                        onClick={handleIKnowThis}
                                        disabled={loading}
                                    >
                                        <CheckCircle size={16} />
                                        <span>I Know This</span>
                                    </button>
                                </div>
                            )}
                            <div className="input-group">
                                <textarea
                                    id="answer-input"
                                    name="answer"
                                    className="answer-input"
                                    placeholder={
                                        requiresAnswer
                                            ? `Share what you know (at least ${MIN_CHARS} characters)...`
                                            : 'Type your message...'
                                    }
                                    value={input}
                                    onChange={(e) => handleInputChange(e.target.value)}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter' && !e.shiftKey && charOk) {
                                            e.preventDefault();
                                            handleSendMessage();
                                        }
                                    }}
                                    disabled={loading}
                                    rows={3}
                                />
                                <div className="input-footer">
                                    <span className={`char-warning ${charWarningVisible ? 'char-warning-visible' : ''}`}>
                                        {charCount}/{MIN_CHARS} characters needed
                                    </span>
                                    <button
                                        className="send-btn"
                                        onClick={handleSendMessage}
                                        disabled={loading || (requiresAnswer && !charOk)}
                                    >
                                        <Send size={18} />
                                    </button>
                                </div>
                            </div>
                        </div>
                    )}
                </>
            )}
        </div>
    );
}
