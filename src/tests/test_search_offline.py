# coding: utf-8
from unittest.mock import Mock
from urllib.parse import quote

import pytest
import requests
import responses

from imdbpie import Imdb
from imdbpie.constants import SEARCH_BASE_URI


@pytest.mark.parametrize('method', ['search_for_title', 'search_for_name'])
@pytest.mark.parametrize('query', [
    '브래지어 끈이 내려갔다', '사관은 논한다', '오징어 게임',
    '이정재', 'Léon', 'Breaking Bad', '1899',
])
@responses.activate
def test_search_preserves_unicode_and_maps_results(method, query):
    encoded = quote(query.replace(' ', '+'), safe='')
    url = SEARCH_BASE_URI + '/suggestion/x/{0}.json'.format(encoded)
    responses.get(url, json={'d': [
        {'id': 'tt10919420', 'l': 'Squid Game', 'q': 'TV series', 'y': 2021},
        {'id': 'nm0497631', 'l': 'Lee Jung-jae'},
    ]})
    with requests.Session() as session:
        session.headers['X-Test-Session'] = 'configured'
        client = Imdb(locale='ko_KR', session=session)
        results = getattr(client, method)(query)
    expected = ([{
        'title': 'Squid Game', 'imdb_id': 'tt10919420',
        'type': 'TV series', 'year': '2021',
    }] if method == 'search_for_title' else [{
        'name': 'Lee Jung-jae', 'imdb_id': 'nm0497631',
    }])
    assert results == expected
    assert len(responses.calls) == 1
    headers = responses.calls[0].request.headers
    assert headers['Accept-Language'] == 'ko_KR'
    assert headers['X-Test-Session'] == 'configured'
    assert 'Authorization' not in headers


@pytest.mark.parametrize('method', ['search_for_title', 'search_for_name'])
@pytest.mark.parametrize('query', ['', '   ', '!?/', '___', '🎬'])
@responses.activate
def test_unsearchable_query_does_not_request(method, query):
    assert getattr(Imdb(), method)(query) == []
    assert len(responses.calls) == 0


@pytest.mark.parametrize('payload', [{}, {'d': []}])
@responses.activate
def test_empty_search_results(payload):
    responses.get(SEARCH_BASE_URI + '/suggestion/x/Example.json', json=payload)
    assert Imdb().search_for_title('Example') == []


@responses.activate
def test_http_error_is_not_an_empty_result():
    responses.get(SEARCH_BASE_URI + '/suggestion/x/Example.json',
                  status=503, json={'d': []})
    with pytest.raises(requests.HTTPError):
        Imdb().search_for_title('Example')


@responses.activate
def test_timeout_is_not_an_empty_result():
    responses.get(SEARCH_BASE_URI + '/suggestion/x/Example.json',
                  body=requests.Timeout())
    with pytest.raises(requests.Timeout):
        Imdb().search_for_title('Example')


@responses.activate
def test_invalid_json_is_not_an_empty_result():
    responses.get(SEARCH_BASE_URI + '/suggestion/x/Example.json', body='oops')
    with pytest.raises(ValueError):
        Imdb().search_for_title('Example')


def test_search_sets_timeout_and_checks_status_before_decoding():
    session = Mock()
    session.get.return_value.raise_for_status.side_effect = requests.HTTPError
    with pytest.raises(requests.HTTPError):
        Imdb(session=session).search_for_title('Example')
    session.get.assert_called_once_with(
        SEARCH_BASE_URI + '/suggestion/x/Example.json',
        headers={'Accept-Language': 'en_US'}, timeout=30,
    )
    session.get.return_value.json.assert_not_called()


@pytest.mark.parametrize('method', ['search_for_title', 'search_for_name'])
@pytest.mark.parametrize('query', ['हिंदी', 'e\u0301'])
@responses.activate
def test_search_preserves_combining_marks(method, query):
    encoded = quote(query, safe='')
    url = SEARCH_BASE_URI + '/suggestion/x/{0}.json'.format(encoded)
    responses.get(url, json={'d': []})
    assert getattr(Imdb(), method)(query) == []
    assert len(responses.calls) == 1
    assert responses.calls[0].request.url == url


@pytest.mark.parametrize('query, expected', [
    ('Mission: Impossible', 'Mission+Impossible'),
    ('M*A*S*H', 'M+A+S+H'),
    ('[REC]² (2009)', 'REC+²+2009'),
    ('___', '___'),
    ('!?/', ''),
    ('हिंदी', 'हिंदी'),
    ('e\u0301', 'e\u0301'),
])
def test_normalize_search_query(query, expected):
    assert Imdb._normalize_search_query(query) == expected
