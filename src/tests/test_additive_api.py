# coding: utf-8
from __future__ import absolute_import, unicode_literals

import json
import re

import pytest
import responses

from imdbpie import Imdb, ImdbAPIError, ImdbFacade
from imdbpie.constants import BASE_URI, GRAPHQL_URI
from imdbpie.objects import (
    Award,
    FilmingLocation,
    Name,
    Title,
    TitleBusiness,
    TitleCertificate,
    TitleName,
    TitleVideo,
    WatchOption,
)


def conn(*nodes, **extra):
    """A GraphQL connection holding ``nodes`` on a single page."""
    connection = {
        'total': len(nodes),
        'pageInfo': {'hasNextPage': False, 'endCursor': None},
        'edges': [{'node': node} for node in nodes],
    }
    connection.update(extra)
    return connection


def person(imdb_id, name):
    return {'id': imdb_id, 'nameText': {'text': name}}


def title_base(imdb_id='tt0111161'):
    return {
        'id': imdb_id,
        'titleText': {'text': 'The Shawshank Redemption'},
        'originalTitleText': {'text': 'The Shawshank Redemption'},
        'titleType': {'id': 'movie', 'canHaveEpisodes': False},
        'releaseYear': {'year': 1994, 'endYear': None},
        'runtime': {'seconds': 8520},
        'primaryImage': {
            'id': 'rm1',
            'url': 'https://m.media-amazon.com/images/poster.jpg',
            'height': 1800,
            'width': 1200,
        },
        'series': None,
    }


def title_core(**overrides):
    title = title_base()
    title.update(
        {
            'ratingsSummary': {
                'aggregateRating': 9.3,
                'voteCount': 3263412,
                'topRanking': {'rank': 1},
            },
            'metacritic': {
                'url': 'https://www.metacritic.com/movie/x',
                'metascore': {'score': 82, 'reviewCount': 22},
            },
            'certificate': {
                'rating': 'R',
                'ratingReason': 'Rated R for language and prison violence',
            },
            'genres': {'genres': [{'text': 'Drama'}]},
            'plots': conn(
                {
                    'id': 'po1',
                    'plotType': 'OUTLINE',
                    'plotText': {'plainText': 'Two imprisoned men bond.'},
                }
            ),
            'spokenLanguages': {'spokenLanguages': [{'id': 'en'}]},
            'countriesOfOrigin': {'countries': [{'id': 'US'}]},
            'akas': conn({'text': 'Il buono'}),
            'runtimes': conn({'seconds': 8520}),
            'productionStatus': {
                'currentProductionStage': {'id': 'released'}
            },
            'principalCredits': [
                {
                    'category': {'id': 'cast'},
                    'credits': [
                        {
                            'category': {'id': 'actor'},
                            'name': person('nm0000209', 'Tim Robbins'),
                            'characters': [{'name': 'Andy Dufresne'}],
                        }
                    ],
                },
                {
                    'category': {'id': 'creator'},
                    'credits': [
                        {'name': person('nm0000175', 'Stephen King')}
                    ],
                },
            ],
            'directors': conn(
                {
                    'category': {'id': 'director'},
                    'name': person('nm0001104', 'Frank Darabont'),
                }
            ),
            'writers': conn(
                {
                    'category': {'id': 'writer'},
                    'name': person('nm0000175', 'Stephen King'),
                    'jobs': [{'text': 'short story'}],
                }
            ),
            'latestTrailer': {
                'id': 'vi1',
                'contentType': {'displayName': {'value': 'Trailer'}},
                'description': {'value': 'Two imprisoned men bond.'},
                'runtime': {'value': 131},
                'playbackURLs': [
                    {'url': 'https://video.example/movie.m3u8'}
                ],
            },
            'wins': {'total': 21},
            'nominations': {'total': 64},
        }
    )
    title.update(overrides)
    return {'title': title}


def title_connection(*nodes):
    """Answer for the paginated title queries."""
    title = title_base()
    title['conn'] = conn(*nodes)
    return {'title': title}


def name_core(imdb_id, missing=()):
    name = {
        'id': imdb_id,
        'nameText': {'text': 'A Person'},
        'primaryImage': {
            'url': 'https://m.media-amazon.com/images/person.jpg',
            'height': 400,
            'width': 311,
        },
        'birthDate': {
            'dateComponents': {'day': 16, 'month': 10, 'year': 1958}
        },
        'birthLocation': {'text': 'West Covina, California, USA'},
        'primaryProfessions': [{'category': {'id': 'actor'}}],
        'height': {'measurement': {'value': 195.58, 'unit': 'CENTIMETER'}},
        'birthName': {'text': 'A Real Name'},
        'knownFor': conn(
            {
                'title': dict(title_base('tt0327056')),
                'summary': {'principalCategory': {'id': 'actor'}},
            }
        ),
    }
    for key in missing:
        name.pop(key)
    return {'name': name}


class FakeGraphql(object):
    """Answers GraphQL requests by operation name."""

    def __init__(self):
        self.answers = {}
        self.requests = []

    def add(self, operation, data):
        self.answers[operation] = data

    def operations(self):
        return [operation for operation, _ in self.requests]

    def __call__(self, request):
        body = json.loads(request.body)
        operation = re.search(r'query (\w+)', body['query']).group(1)
        self.requests.append((operation, body['variables']))
        self.headers = request.headers
        answer = self.answers[operation]
        if callable(answer):
            answer = answer(body['variables'])
        if isinstance(answer, tuple):
            status, payload = answer
            return (status, {}, json.dumps(payload))
        return (200, {}, json.dumps({'data': answer}))


@pytest.fixture
def client(tmp_path):
    client = Imdb()
    client._cachedir = str(tmp_path)
    client.clear_cache()
    return client


@pytest.fixture
def facade(client):
    return ImdbFacade(client=client)


@pytest.fixture
def mocked():
    fake = FakeGraphql()
    fake.add('TitleCore', title_core())
    fake.add(
        'TitleCredits',
        title_connection(
            {
                'category': {'id': 'actor'},
                'name': person('nm0000209', 'Tim Robbins'),
            }
        ),
    )
    fake.add(
        'TitleReleaseDates',
        title_connection(
            {'day': 14, 'month': 10, 'year': 1994, 'country': {'id': 'US'}}
        ),
    )
    fake.add('NameCore', lambda variables: name_core(variables['id']))
    fake.add('NameCredits', {'name': dict(person('nm0', 'A'), conn=conn())})
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, GRAPHQL_URI, callback=fake)
        yield fake


class TestTitleAdditions(object):
    def test_new_fields_are_populated(self, facade, mocked):
        title = facade.get_title('tt0111161')

        assert isinstance(title, Title)
        assert title.metacritic == 82
        assert title.spoken_languages == ('en',)
        assert title.countries == ('US',)
        assert title.alternate_titles == ('Il buono',)
        assert title.alternate_titles_count == 1
        assert title.top_rank == {'rank': 1, 'rankType': 'topMovies'}
        assert title.awards_summary == {
            'awardsSummary': {
                'otherWinsCount': 21,
                'otherNominationsCount': 43,
            }
        }
        assert title.production_status == {'status': 'released'}
        assert title.certificate_reason == (
            'Rated R for language and prison violence'
        )
        assert isinstance(title.trailer, TitleVideo)
        assert title.trailer.url == 'https://video.example/movie.m3u8'
        assert title.trailer.duration_seconds == 131

    def test_existing_fields_unchanged(self, facade, mocked):
        title = facade.get_title('tt0111161')

        assert title.imdb_id == 'tt0111161'
        assert title.title == 'The Shawshank Redemption'
        assert title.year == 1994
        assert title.type == 'movie'
        assert title.rating == 9.3
        assert title.rating_count == 3263412
        assert title.runtime == 142
        assert title.genres == ('drama',)
        assert title.certification == 'R'
        assert title.plot_outline == 'Two imprisoned men bond.'
        assert title.episodes == ()
        assert title.creators[0].imdb_id == 'nm0000175'
        assert title.creators[0].job == 'creator'
        assert [writer.imdb_id for writer in title.writers] == ['nm0000175']
        assert title.directors[0].name == 'Frank Darabont'
        assert title.stars[0].characters == ('Andy Dufresne',)
        assert title.stars[0].category == 'actor'
        assert title.credits[0].imdb_id == 'nm0000209'
        assert title.release_date.isoformat() == '1994-10-14'
        assert title.releases[0].region == 'US'
        assert title.image.width == 1200

    def test_core_payload_fetched_once(self, facade, mocked):
        facade.get_title('tt0111161')

        assert sorted(mocked.operations()) == [
            'TitleCore',
            'TitleCredits',
            'TitleReleaseDates',
        ]

    def test_cache_ttl_zero_disables_cache(self, tmp_path, mocked):
        client = Imdb(cache_ttl=0)
        facade = ImdbFacade(client=client)
        facade.get_title('tt0111161')

        assert mocked.operations().count('TitleCore') == 8
        assert len(mocked.requests) == 10

    def test_clear_cache(self, facade, mocked):
        facade.get_title('tt0111161')
        facade._client.clear_cache()
        facade.get_title('tt0111161')

        assert len(mocked.requests) == 6

    def test_title_without_release_dates(self, facade, mocked):
        mocked.add('TitleReleaseDates', title_connection())

        title = facade.get_title('tt0111161')

        assert title.release_date is None
        assert title.releases == ()

    def test_episode_has_season_and_episode(self, facade, mocked):
        mocked.add(
            'TitleCore',
            title_core(
                titleType={'id': 'tvEpisode', 'canHaveEpisodes': False},
                series={
                    'series': {'id': 'tt0096697'},
                    'episodeNumber': {'episodeNumber': 16, 'seasonNumber': 26},
                },
            ),
        )

        title = facade.get_title('tt0111161')

        assert title.type == 'tvepisode'
        assert (title.season, title.episode) == (26, 16)


class TestNewTitleMethods(object):
    def test_get_title_watch_options(self, facade, mocked):
        title = title_base()
        title['watchOptionsByCategory'] = {
            'categorizedWatchOptionsList': [
                {
                    'categoryName': {'value': 'STREAMING'},
                    'watchOptions': [
                        {
                            'title': {'value': 'Watch on HBO Max'},
                            'description': {'value': 'with subscription'},
                            'link': 'https://play.max.com/x',
                            'provider': {
                                'id': 'amzn1.imdb.w2w.provider.hbo_max',
                                'name': {'value': 'HBO Max'},
                            },
                        }
                    ],
                }
            ]
        }
        mocked.add('WatchOptions', {'title': title})

        options = facade.get_title_watch_options('tt0111161')

        assert len(options) == 1
        assert isinstance(options[0], WatchOption)
        assert options[0].provider == 'HBO Max'
        assert options[0].category == 'streaming'
        assert options[0].url == 'https://play.max.com/x'
        assert options[0].provider_id == 'hbo_max'
        assert options[0].notes == 'with subscription'

    def test_get_title_business(self, facade, mocked):
        mocked.add(
            'TitleCore',
            title_core(
                productionBudget={
                    'budget': {'amount': 25000000, 'currency': 'USD'}
                },
                worldwide={'total': {'amount': 58500000, 'currency': 'USD'}},
                domestic={'total': {'amount': 28767189, 'currency': 'USD'}},
                openingWeekendGross={
                    'gross': {'total': {'amount': 727327, 'currency': 'USD'}},
                    'weekendEndDate': '1994-09-25',
                },
            ),
        )

        business = facade.get_title_business('tt0111161')

        assert isinstance(business, TitleBusiness)
        assert business.budget['amount'] == 25000000
        assert business.worldwide_gross == {
            'amount': 58500000,
            'currency': 'USD',
        }
        assert business.gross[0]['total']['amount'] == 28767189
        assert business.opening_weekend_gross[0]['total']['amount'] == 727327

    def test_get_title_business_without_worldwide_total(self, facade, mocked):
        mocked.add(
            'TitleCore',
            title_core(domestic={'total': {'amount': 1, 'currency': 'USD'}}),
        )

        business = facade.get_title_business('tt0111161')

        assert business.worldwide_gross is None
        assert business.budget is None

    def test_get_title_keywords(self, facade, mocked):
        mocked.add(
            'TitleKeywords',
            title_connection({'text': 'prison'}, {'text': 'friendship'}),
        )

        assert facade.get_title_keywords('tt0111161') == (
            'prison',
            'friendship',
        )

    def test_get_title_certificates(self, facade, mocked):
        mocked.add(
            'TitleCertificates',
            title_connection(
                {
                    'rating': '14A',
                    'country': {'id': 'CA'},
                    'attributes': [{'text': 'Alberta'}],
                },
                {'rating': 'R', 'country': {'id': 'US'}},
            ),
        )

        certificates = facade.get_title_certificates('tt0111161')

        assert len(certificates) == 2
        assert all(isinstance(c, TitleCertificate) for c in certificates)
        assert certificates[0].country == 'CA'
        assert certificates[0].attributes == ('Alberta',)

    def test_get_title_filming_locations(self, facade, mocked):
        mocked.add(
            'TitleFilmingLocations',
            title_connection(
                {
                    'id': 'lc1',
                    'text': 'Butler, Ohio, USA',
                    'displayableProperty': {
                        'qualifiersInMarkdownList': [
                            {'plainText': 'The closing scene.'}
                        ]
                    },
                }
            ),
        )

        locations = facade.get_title_filming_locations('tt0111161')

        assert isinstance(locations[0], FilmingLocation)
        assert locations[0].location == 'Butler, Ohio, USA'
        assert locations[0].notes == ('The closing scene.',)

    def test_get_title_crazy_credits(self, facade, mocked):
        mocked.add(
            'TitleCrazyCredits',
            title_connection(
                {'id': 'cz1', 'text': {'plainText': 'Credited as "Fat Ass".'}}
            ),
        )

        assert facade.get_title_crazy_credits('tt0111161') == (
            'Credited as "Fat Ass".',
        )

    def test_get_title_principals(self, facade, mocked):
        mocked.add(
            'TitleCore',
            title_core(
                principalCredits=[
                    {
                        'category': {'id': 'cast'},
                        'credits': [
                            {
                                'category': {'id': 'actor'},
                                'name': person('nm0000209', 'Tim Robbins'),
                                'characters': [{'name': 'Andy Dufresne'}],
                                'jobs': [{'text': 'Director'}],
                            }
                        ],
                    }
                ]
            ),
        )

        principals = facade.get_title_principals('tt0111161')

        assert principals[0].job == 'Director'
        assert isinstance(principals[0], TitleName)
        assert principals[0].imdb_id == 'nm0000209'
        assert principals[0].characters == ('Andy Dufresne',)


class TestNameAdditions(object):
    def test_new_fields_are_populated(self, facade, mocked):
        mocked.add(
            'NameCredits',
            {
                'name': dict(
                    person('nm0000209', 'A Person'),
                    conn=conn({'title': title_base('tt0327056')}),
                )
            },
        )

        person_ = facade.get_name('nm0000209')

        assert isinstance(person_, Name)
        assert person_.jobs == ('actor',)
        assert person_.known_for == ('tt0327056',)
        assert person_.filmography == ('tt0327056',)
        assert person_.real_name == 'A Real Name'
        assert person_.height_centimeters == 195.58
        assert person_.gender == 'male'
        assert person_.date_of_birth.isoformat() == '1958-10-16'
        assert person_.birth_place == 'West Covina, California, USA'
        assert person_.image.width == 311

    @pytest.mark.parametrize(
        'imdb_id,missing,attribute',
        [
            ('nm0047113', 'primaryProfessions', 'gender'),
            ('nm0087925', 'birthDate', 'date_of_birth'),
            ('nm0374658', 'birthLocation', 'birth_place'),
            ('nm0374659', 'primaryImage', 'image'),
        ],
    )
    def test_missing_optional_fields(
        self, facade, mocked, imdb_id, missing, attribute
    ):
        mocked.add('NameCore', name_core(imdb_id, missing=(missing,)))

        person_ = facade.get_name(imdb_id)

        assert person_.name == 'A Person'
        assert person_.filmography == ()
        assert getattr(person_, attribute) is None

    @pytest.mark.parametrize(
        'components,expected',
        [
            ({'day': None, 'month': 8, 'year': 1896}, (1896, 8)),
            ({'day': None, 'month': None, 'year': 1873}, (1873,)),
        ],
    )
    def test_partial_birth_date(self, facade, mocked, components, expected):
        payload = name_core('nm0047800')
        payload['name']['birthDate'] = {'dateComponents': components}
        mocked.add('NameCore', payload)

        born = facade.get_name('nm0047800').date_of_birth

        assert (born.year, born.month)[: len(expected)] == expected

    def test_gender_falls_back_on_biography(self, facade, mocked):
        payload = name_core('nm1799952', missing=('primaryProfessions',))
        payload['name']['bios'] = conn(
            {'id': 'mb1', 'text': {'plainText': 'She was born in 1873.'}}
        )
        mocked.add('NameCore', payload)

        person_ = facade.get_name('nm1799952')

        assert person_.gender == 'female'
        assert person_.bios == ('She was born in 1873.',)

    def test_get_name_known_for(self, facade, mocked):
        payload = name_core('nm0000209')
        payload['name']['knownFor'] = conn(
            {'title': title_base('tt0327056')},
            {'title': title_base('tt0105151')},
        )
        mocked.add('NameCore', payload)

        assert facade.get_name_known_for('nm0000209') == (
            'tt0327056',
            'tt0105151',
        )

    def test_get_name_awards(self, facade, mocked):
        mocked.add(
            'NameAwardNominations',
            {
                'name': dict(
                    person('nm0000209', 'A Person'),
                    conn=conn(
                        {
                            'id': 'an1',
                            'isWinner': True,
                            'award': {
                                'text': 'Oscar',
                                'year': 1995,
                                'category': {'text': 'Best Actor'},
                                'eventEdition': {
                                    'event': {'text': 'Academy Awards'}
                                },
                            },
                            'awardedEntities': {
                                'secondaryAwardTitles': [
                                    {'title': {'id': 'tt0111161'}}
                                ]
                            },
                        }
                    ),
                )
            },
        )

        awards = facade.get_name_awards('nm0000209')

        assert isinstance(awards[0], Award)
        assert awards[0].name == 'Oscar'
        assert awards[0].category == 'Best Actor'
        assert awards[0].year == 1995
        assert awards[0].event_name == 'Academy Awards'
        assert awards[0].won is True
        assert awards[0].title_ids == ('tt0111161',)


class TestClientAdditions(object):
    def test_new_client_methods_return_resource_dicts(self, client, mocked):
        mocked.add('TitleKeywords', title_connection({'text': 'prison'}))

        resource = client.get_title_keywords('tt0111161')

        assert resource['keywords'] == ['prison']
        assert resource['id'] == '/title/tt0111161/'

    def test_cache_ttl_is_a_keyword_argument(self):
        assert Imdb().cache_ttl == 300
        assert Imdb('en_US').locale == 'en_US'
        assert Imdb('en_US', True).exclude_episodes is True
        assert Imdb(cache_ttl=0).cache_ttl == 0

    def test_parse_id_raises_value_error(self, facade):
        with pytest.raises(ValueError):
            facade._parse_id('not an id')

    def test_cached_payload_is_copied(self, client, mocked):
        url = BASE_URI + '/title/tt0111161/keywords'
        mocked.add('TitleKeywords', title_connection({'text': 'prison'}))

        first = client._get_cached(url)
        first['resource']['keywords'].append('mutated')

        assert client._get_cached(url)['resource']['keywords'] == ['prison']
        assert len(mocked.requests) == 1

    def test_cache_is_bounded(self, client, mocked):
        client.CACHE_MAX_ENTRIES = 2
        mocked.add('TitleKeywords', title_connection({'text': 'prison'}))
        for index in range(3):
            path = '/title/tt011116{0}/keywords'.format(index)
            client._get_cached(BASE_URI + path)

        assert len(client._resource_cache) == 2

    def test_error_response_is_not_cached(self, client, mocked):
        mocked.add('TitleCore', (500, {'errors': [{'message': 'transient'}]}))

        for _ in range(2):
            with pytest.raises(ImdbAPIError):
                client.get_title_genres('tt0111161')

        assert client._resource_cache == {}
        assert len(mocked.requests) == 2

    def test_unknown_client_attribute_still_raises(self, client):
        with pytest.raises(AttributeError):
            client.get_title_nonexistent


class TestGraphqlTransport(object):
    def test_request_names_a_client(self, mocked):
        client = Imdb(locale='de_DE')

        client.get_title_genres('tt0111161')

        # Without this header the GraphQL edge answers 403.
        assert mocked.headers['x-imdb-client-name'] == (
            'imdb-web-next-localized'
        )
        assert mocked.headers['x-imdb-user-country'] == 'DE'
        assert mocked.headers['x-imdb-user-language'] == 'de-DE'
        assert mocked.headers['Accept-Language'] == 'de_DE'

    def test_no_request_reaches_the_retired_api(self, facade, mocked):
        facade.get_title('tt0111161')

        assert all(
            call.request.url == GRAPHQL_URI
            for call in responses.calls
        )

    def test_blocked_request_raises_api_error(self, client, mocked):
        mocked.add('TitleCore', (403, {}))

        with pytest.raises(ImdbAPIError) as error:
            client.get_title('tt0111161')

        assert '403' in str(error.value)

    def test_unknown_id_raises_lookup_error(self, client, mocked):
        # GraphQL answers unknown ids with an object of nulls, not a 404.
        mocked.add('TitleCore', {'title': {'id': 'tt9999999'}})

        with pytest.raises(LookupError):
            client.get_title('tt9999999')
        assert client.title_exists('tt9999999') is False

    def test_redirected_id_raises_lookup_error(self, client, mocked):
        mocked.add('TitleCore', {'title': title_base('tt0000013')})

        assert client.is_redirection_title('tt0000021') is True
        with pytest.raises(LookupError):
            client.get_title('tt0000021')

    def test_every_page_is_followed(self, client, mocked):
        def pages(variables):
            last = variables['after'] == 'cursor-1'
            title = title_base()
            title['conn'] = conn(
                {'text': 'second' if last else 'first'},
                total=2,
                pageInfo={
                    'hasNextPage': not last,
                    'endCursor': None if last else 'cursor-1',
                },
            )
            return {'title': title}

        mocked.add('TitleKeywords', pages)

        resource = client.get_title_keywords('tt0111161')

        assert resource['keywords'] == ['first', 'second']
        assert [v['after'] for _, v in mocked.requests[-2:]] == [
            None,
            'cursor-1',
        ]

    def test_episodes_of_a_movie_raise_lookup_error(self, client, mocked):
        with pytest.raises(LookupError):
            client.get_title_episodes('tt0111161')

    def test_episodes_are_grouped_by_season(self, client, mocked):
        mocked.add(
            'TitleCore',
            title_core(titleType={'id': 'tvSeries', 'canHaveEpisodes': True}),
        )

        def episode(imdb_id, season, number):
            base = title_base(imdb_id)
            base['series'] = {
                'episodeNumber': {
                    'episodeNumber': number,
                    'seasonNumber': season,
                }
            }
            return base

        title = title_base()
        title['episodes'] = {
            'conn': conn(
                episode('tt0000002', 2, 1),
                episode('tt0000001', 1, 1),
            )
        }
        mocked.add('TitleEpisodes', {'title': title})

        seasons = client.get_title_episodes('tt0111161')['seasons']

        assert [season['season'] for season in seasons] == [1, 2]
        assert seasons[0]['episodes'][0]['id'] == '/title/tt0000001/'
