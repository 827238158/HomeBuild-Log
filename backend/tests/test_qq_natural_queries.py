import asyncio
import json
from threading import Event
from types import SimpleNamespace

import httpx

from app import qq_bot_commands
from app.db import create_session_factory
from app.qq_bot_store import BotConfig
from app.qq_conversation import QuestionRoute, route_question
from app.qq_todos import TodoChangePlan, TodoClarification, todo_reply
from tests.test_qq_todos import AI, NOW, _provider
from tests.test_weekly_todos import URL, _client


def _play(tmp_path, monkeypatch, play, *, enabled=True, **callbacks):
    config = BotConfig(
        '1001', 'secret', 'group', 'bound', commands_enabled=True,
        natural_queries_enabled=enabled,
    )
    replies = {}
    store = SimpleNamespace(read=lambda: config)

    async def run():
        finished = asyncio.Event()

        async def listen(_app_id, _secret, _kind, _recipient, handle, *, accepts_command):
            await play(handle, accepts_command)
            finished.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(qq_bot_commands, 'listen_commands', listen)
        monkeypatch.setattr(
            qq_bot_commands, 'send_reply',
            lambda pages, *_args: replies.update({_args[-1]: '\n'.join(pages)}),
        )
        listener = qq_bot_commands.CommandListener(store, tmp_path / 'records', **callbacks)
        task = asyncio.create_task(listener.run(config, Event()))
        done = asyncio.create_task(finished.wait())
        try:
            async with asyncio.timeout(5):
                await asyncio.wait((task, done), return_when=asyncio.FIRST_COMPLETED)
                if task.done():
                    task.result()
        finally:
            task.cancel()
            done.cancel()
            await asyncio.gather(task, done, return_exceptions=True)

    asyncio.run(run())
    return replies


def test_natural_questions_route_again_on_each_turn_and_after_idle(tmp_path, monkeypatch):
    actions = {
        '这周还有什么活没收尾？': 'todo',
        '这些活已经花了多少钱？': 'ledger',
        '罗列进度顺便算下累计付款': 'both',
        '把上次瓷砖款改为六百': 'manual_ledger',
        '把冰箱验收挪到下个月': 'manual_todo',
        '上回那个呢？': 'clarify',
        '下一批有什么没做？': 'todo',
    }
    prompts = {}
    processed = []

    def respond(request):
        messages = json.loads(request.content)['messages']
        question = messages[-1]['content']
        prompts[question] = messages[1:-1]
        draft = {'action': actions[question]}
        if draft['action'] == 'clarify':
            draft['question'] = '你指的是哪一条待办或哪一笔账？'
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(draft)}}]})

    def todo(question, key, active, history, pending, clarification_only):
        assert pending is None and clarification_only and active()
        processed.append(('todo', question))
        return ['待办结果：冰箱验收还没完成']

    def ledger(question, history):
        processed.append(('ledger', question))
        return '账本结果：已付款 ¥680.00'

    async def play(handle, accepts):
        loop = asyncio.get_running_loop()
        call_later = loop.call_later
        idle = []

        def track_expiry(delay, callback, *args, **kwargs):
            if delay == 15 * 60:
                idle.append(callback)
            return call_later(delay, callback, *args, **kwargs)

        monkeypatch.setattr(loop, 'call_later', track_expiry)
        assert not accepts('')
        assert not accepts('/未知指令')
        for index, question in enumerate(actions):
            if index == len(actions) - 1:
                idle[-1]()
            assert accepts(question)
            await handle(question, str(index))

    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        replies = _play(
            tmp_path, monkeypatch, play, ledger_reply=ledger, todo_reply=todo,
            route_question=lambda question, history: route_question(AI, mimo, question, history),
        )

    first, second, both, *_other_messages, fresh = actions
    assert prompts[first] == prompts[fresh] == []
    assert first in prompts[second][0]['content']
    assert '冰箱验收' in prompts[second][1]['content']
    assert set(processed) == {('todo', first), ('ledger', second), ('todo', both),
                              ('ledger', both), ('todo', fresh)}
    assert '冰箱验收' in replies['2'] and '¥680.00' in replies['2']
    assert 'HomeBuild Log' in replies['3'] and '账本' in replies['3']
    assert 'HomeBuild Log' in replies['4'] and '待办与问题' in replies['4']
    assert replies['5'] == '你指的是哪一条待办或哪一笔账？'


def test_natural_query_toggle_off_keeps_slash_commands(tmp_path, monkeypatch):
    async def play(handle, accepts):
        assert not accepts('买瓷砖花了多少？')
        await handle('买瓷砖花了多少？', 'text')
        assert accepts('/查账 买瓷砖花了多少？')
        await handle('/查账 买瓷砖花了多少？', 'slash')

    def route(_question, _history):
        raise AssertionError('关闭自然查询时不应请求 MiMo 选择查询入口')

    replies = _play(
        tmp_path, monkeypatch, play, enabled=False, route_question=route,
        ledger_reply=lambda question, history: '瓷砖付款 ¥680.00',
    )
    assert replies == {'slash': '瓷砖付款 ¥680.00'}


def test_natural_query_cannot_write_even_if_model_routes_it_as_lookup(tmp_path, monkeypatch):
    client = _client()
    sessions = create_session_factory(client.app.state.engine)
    message = '明天请记得量窗户'

    async def play(handle, _accepts):
        await handle(message, 'natural')
        assert client.get(f'{URL}?start=2026-12-24').json() == []
        await handle(f'/代办 {message}', 'slash')

    with _provider({'action': 'add', 'plan': 1, 'new_text': '量窗户'}) as mimo:
        def todo(question, key, active, history, pending, clarification_only):
            return todo_reply(
                sessions, AI, mimo, question, key, active, now=NOW, history=history,
                pending=pending, clarification_only=clarification_only,
            )

        replies = _play(
            tmp_path, monkeypatch, play, todo_reply=todo,
            route_question=lambda question, history: QuestionRoute(action='todo'),
        )

    assert 'HomeBuild Log' in replies['natural'] and '待办与问题' in replies['natural']
    assert '已新增待办' in replies['slash']
    (row,) = client.get(f'{URL}?start=2026-12-24').json()
    assert (row['text'], row['date']) == ('量窗户', '2026-12-25')


def test_natural_question_uses_actual_todo_date_to_correct_a_claim(tmp_path, monkeypatch):
    client = _client()
    sessions = create_session_factory(client.app.state.engine)
    title = '次卧美的空调安装'
    row = client.post(URL, json={'date': '2026-12-24', 'text': title}).json()
    completed = client.patch(f'{URL}/{row["id"]}', json={
        'version': row['version'], 'done': True, 'completed_date': '2026-12-22',
    }).json()
    question = '次卧美的空调是昨天装完的吗？'
    answer = '次卧美的空调是 12 月 22 日装完的，计划日是 12 月 24 日。'

    def respond(request):
        messages = json.loads(request.content)['messages']
        system = messages[0]['content']
        assert messages[-1]['content'] == question
        if '本轮查询结果：' in system:
            assert '"completed_date": "2026-12-22"' in system and title in system
            draft = {'answer': answer}
        elif '待核实的日期和状态' in system:
            draft = {'query': {'keywords': ['空调'], 'status': 'all'}}
        else:
            draft = {'action': 'todo'}
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(draft)}}]})

    async def play(handle, _accepts):
        await handle(question, 'direct')

    with httpx.Client(transport=httpx.MockTransport(respond)) as mimo:
        def todo(question, key, active, history, pending, clarification_only):
            return todo_reply(
                sessions, AI, mimo, question, key, active, now=NOW, history=history,
                pending=pending, clarification_only=clarification_only,
            )

        replies = _play(
            tmp_path, monkeypatch, play, todo_reply=todo,
            route_question=lambda question, history: route_question(AI, mimo, question, history),
        )

    assert replies == {'direct': answer}
    assert client.get(f'{URL}?start=2026-12-24').json() == [completed]


def test_natural_lookup_does_not_consume_a_slash_todo_confirmation(tmp_path, monkeypatch):
    plan = TodoChangePlan('空调好了', [], [], NOW, {}, {}, {})
    pending_calls = []

    def todo(question, key, active, history, pending, clarification_only):
        pending_calls.append((question, pending, clarification_only))
        if question == '空调好了':
            return TodoClarification(['次卧还是主卧？'], plan)
        if question == '次卧那条':
            return ['已完成次卧空调']
        return ['冰箱验收还没完成']

    action = {'冰箱验收做了吗？': 'todo', '次卧那条': 'continue_todo'}

    async def play(handle, _accepts):
        await handle('/代办 空调好了', 'slash')
        await handle('冰箱验收做了吗？', 'lookup')
        await handle('次卧那条', 'confirm')

    replies = _play(
        tmp_path, monkeypatch, play, todo_reply=todo,
        route_question=lambda question, history: QuestionRoute(action=action[question]),
    )
    assert pending_calls == [
        ('空调好了', None, False), ('冰箱验收做了吗？', None, True),
        ('次卧那条', plan, True),
    ]
    assert replies == {'slash': '次卧还是主卧？', 'lookup': '冰箱验收还没完成',
                       'confirm': '已完成次卧空调'}
