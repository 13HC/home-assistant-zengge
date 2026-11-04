"""Zengge connect API"""
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.backends import default_backend
import binascii
import requests
import logging
import asyncio
import hashlib
import urllib
import json
import uuid
import time
import aiohttp

MAGICHUE_COUNTRY_SERVERS = [{'nationName': 'Australian', 'nationCode': 'AU', 'serverApi': 'oameshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'oa.meshbroker.magichue.net'}, {'nationName': 'Avalon', 'nationCode': 'AL', 'serverApi': 'ttmeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'tt.meshbroker.magichue.net'}, {'nationName': 'China', 'nationCode': 'CN', 'serverApi': 'cnmeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'cn.meshbroker.magichue.net'}, {'nationName': 'England', 'nationCode': 'GB', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'Espana', 'nationCode': 'ES', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'France', 'nationCode': 'FR', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'Germany', 'nationCode': 'DE', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'Italy', 'nationCode': 'IT', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'Japan', 'nationCode': 'JP', 'serverApi': 'dymeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'dy.meshbroker.magichue.net'}, {'nationName': 'Russia', 'nationCode': 'RU', 'serverApi': 'eumeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'eu.meshbroker.magichue.net'}, {'nationName': 'United States', 'nationCode': 'US', 'serverApi': 'usmeshcloud.magichue.net:8081/MeshClouds/', 'brokerApi': 'us.meshbroker.magichue.net'}]
MAGICHUE_COUNTRY_SERVER = MAGICHUE_COUNTRY_SERVERS[10]['serverApi'] #Set US server by default
MAGICHUE_CONNECTURL = "http://" + MAGICHUE_COUNTRY_SERVER
MAGICHUE_NATION_DATA_ENDPOINT = "apixp/MeshData/loadNationDataNew/ZG?language=en"
MAGICHUE_USER_LOGIN_ENDPOINT = "apixp/User001/LoginForUser/ZG"
MAGICHUE_GET_MESH_ENDPOINT = 'apixp/MeshData/GetMyMeshPlaceItems/ZG?userId='
MAGICHUE_GET_MESH_DEVICES_ENDPOINT = 'apixp/MeshData/GetMyMeshDeviceItems/ZG?placeUniID=&userId='

_LOGGER = logging.getLogger(__name__)

def get_country_server(country):
    for item in MAGICHUE_COUNTRY_SERVERS:
        if item['nationCode'] == country:
            return item['serverApi']
    return MAGICHUE_COUNTRY_SERVERS[10]['serverApi'] #return US server by default


class ZenggeConnect:

    def __init__(self, username: str, password: str, country: str, installation_id: str = None):
        global MAGICHUE_COUNTRY_SERVER,MAGICHUE_CONNECTURL
        self._username = username
        self._password = password
        self._country = country

        self._md5password = hashlib.md5(password.encode()).hexdigest()

        self._user_id = None
        self._auth_token = None
        self._device_secret = None
        self._mesh = None
        self._installation_id = installation_id

        if not self._installation_id:
            self._installation_id = str(uuid.uuid4())

        if country and country != '':
            MAGICHUE_COUNTRY_SERVER = get_country_server(country)
            MAGICHUE_CONNECTURL = "http://" + MAGICHUE_COUNTRY_SERVER
            _LOGGER.info("Zengge server set to: " + country + " - " + MAGICHUE_COUNTRY_SERVER)


        self.login()
        #self.credentials()

    def generate_timestampcheckcode(self):
        SECRET_KEY = "0FC154F9C01DFA9656524A0EFABC994F"
        timestamp = str(int(time.time()*1000))
        value = ("ZG" + timestamp).encode()
        backend = default_backend()
        key = (SECRET_KEY).encode()
        encryptor = Cipher(algorithms.AES(key), modes.ECB(), backend).encryptor()
        padder = padding.PKCS7(algorithms.AES(key).block_size).padder()
        padded_data = padder.update(value) + padder.finalize()
        encrypted_text = encryptor.update(padded_data) + encryptor.finalize()
        checkcode = binascii.hexlify(encrypted_text).decode()
        return timestamp,checkcode

    def login(self):
        timestampcheckcode = self.generate_timestampcheckcode()
        timestamp = timestampcheckcode[0]
        checkcode = timestampcheckcode[1]
        payload = dict(userID=self._username, password=self._md5password, appSys='Android', timestamp=timestamp, appVer='', checkcode=checkcode)

        headers = {
            'User-Agent': 'HaoDeng/1.5.7(ANDROID,10,en-US)',
            'Accept-Language': 'en-US',
            'Accept': 'application/json',
            'token': '',
            'Content-Type': 'application/json',
            'Accept-Encoding': 'gzip'
        }

        response = requests.post(MAGICHUE_CONNECTURL + MAGICHUE_USER_LOGIN_ENDPOINT, headers=headers, json=payload)
        _LOGGER.info("Zengge server response: " + repr(response.json()))

        if response.status_code != 200:
            _LOGGER.error('Web request failed - ', response.status_code)
            raise Exception('Web request failed - ', response.status_code)

        responseJSON = response.json()

        if responseJSON['ok'] == False:
            _LOGGER.error('Login failed - ' + responseJSON['err_msg'])
            raise Exception('Login failed - ' + responseJSON['err_msg'])

        resultJSON = responseJSON['result']
        self._user_id = resultJSON['userId']
        self._auth_token = resultJSON['auth_token']
        self._device_secret = resultJSON['deviceSecret']

    def places(self):
        """Return all mesh places for this account."""
        if self._auth_token is None or self._user_id is None:
            raise Exception('No login session detected!')

        headers = {
            'User-Agent': 'HaoDeng/1.5.7(ANDROID,10,en-US)',
            'Accept-Language': 'en-US',
            'Accept': 'application/json',
            'token': self._auth_token,
            'Content-Type': 'application/json',
            'Accept-Encoding': 'gzip'
        }

        response = requests.get(
            MAGICHUE_CONNECTURL + MAGICHUE_GET_MESH_ENDPOINT + urllib.parse.quote_plus(self._user_id),
            headers=headers,
        )
        if response.status_code != 200:
            raise Exception('Loading places failed - %s' % response.text)

        result = response.json().get('result') or []
        if not isinstance(result, list):
            raise Exception('Unexpected places payload: %s' % response.json())

        _LOGGER.info('Found %d mesh place(s)', len(result))
        for idx, place in enumerate(result):
            _LOGGER.debug(
                'Place[%d]: name=%s placeUniID=%s',
                idx,
                place.get('displayName') or place.get('placeName'),
                place.get('placeUniID'),
            )
        return result

    def credentials_for_place(self, place: dict) -> dict:
        """Extract mesh credentials from a place object."""
        return {
            'meshKey': place['meshKey'],
            'meshPassword': place['meshPassword'],
            'meshLTK': place['meshLTK'],
            'placeUniID': place['placeUniID'],
            'name': place.get('displayName') or place.get('placeName') or place['placeUniID'],
        }

    def credentials(self):
        """Legacy: first place only (kept for compatibility)."""
        if self._mesh is not None:
            return self._mesh
        places = self.places()
        if not places:
            raise Exception('No mesh places found for this account')
        self._mesh = places[0]
        return self._mesh

    async def devices_for_place(self, place_uni_id: str):
        """Fetch devices for a specific placeUniID."""
        if self._auth_token is None or self._user_id is None:
            raise Exception('No login session detected!')

        headers = {
            'User-Agent': 'HaoDeng/1.5.7(ANDROID,10,en-US)',
            'Accept-Language': 'en-US',
            'Accept': 'application/json',
            'token': self._auth_token,
            'Content-Type': 'application/json',
            'Accept-Encoding': 'gzip'
        }

        endpoint = MAGICHUE_GET_MESH_DEVICES_ENDPOINT
        endpoint = endpoint.replace('placeUniID=', 'placeUniID=' + place_uni_id)
        endpoint = endpoint.replace('userId=', 'userId=' + urllib.parse.quote_plus(self._user_id))

        async with aiohttp.ClientSession() as session:
            async with session.get(MAGICHUE_CONNECTURL + endpoint, headers=headers) as response:
                body = await response.json()
                if response.status != 200:
                    raise Exception(
                        'Device retrieval for mesh failed - %s' % body.get('error', body)
                    )
                return body.get('result') or []

    async def devices(self):
        """Legacy: devices for first place only."""
        places = self.places()
        if not places:
            return []
        self._mesh = places[0]
        return await self.devices_for_place(places[0]['placeUniID'])