export const STREAM_PROTOCOL_STATUS = {
  IDLE: 'idle',
  CONNECTING_WEBRTC: 'connecting-webrtc',
  PLAYING_WEBRTC: 'playing-webrtc',
  FALLBACK_HLS: 'fallback-hls',
  PLAYING_HLS: 'playing-hls',
  ERROR: 'error'
}

const DEFAULT_WEBRTC_TIMEOUT = 15000

const ensureAbsoluteUrl = (url) => {
  if (!url) return ''
  if (/^https?:\/\//.test(url)) return url
  return url.startsWith('/') ? url : `/${url}`
}

const buildSdpFragment = (candidates, mid = '0', ufrag) => {
  const lines = ['a=ice-options:trickle']

  if (ufrag) {
    lines.push(`a=ice-ufrag:${ufrag}`)
  }

  lines.push(`a=mid:${mid}`)

  candidates.forEach((candidate) => {
    if (candidate.candidate) {
      lines.push(`a=${candidate.candidate}`)
    }
    if (candidate.usernameFragment && !ufrag) {
      lines.unshift(`a=ice-ufrag:${candidate.usernameFragment}`)
    }
  })

  lines.push('a=end-of-candidates')
  return lines.join('\r\n') + '\r\n'
}

const waitForIceCompletion = async (peerConnection) => {
  if (peerConnection.iceGatheringState === 'complete') {
    return
  }

  await new Promise((resolve) => {
    const onStateChange = () => {
      if (peerConnection.iceGatheringState === 'complete') {
        peerConnection.removeEventListener('icegatheringstatechange', onStateChange)
        resolve()
      }
    }

    peerConnection.addEventListener('icegatheringstatechange', onStateChange)
  })
}

const waitForPlaying = (video, timeoutMs) => {
  return new Promise((resolve, reject) => {
    const onLoadedMetadata = () => {
      console.log('[videoPlayback] video event: loadedmetadata', {
        readyState: video.readyState,
        networkState: video.networkState,
        muted: video.muted,
        paused: video.paused,
        currentTime: video.currentTime,
        videoWidth: video.videoWidth,
        videoHeight: video.videoHeight
      })
    }

    const onLoadedData = () => {
      console.log('[videoPlayback] video event: loadeddata', {
        readyState: video.readyState,
        currentTime: video.currentTime,
        videoWidth: video.videoWidth,
        videoHeight: video.videoHeight
      })
    }

    const onCanPlay = () => {
      console.log('[videoPlayback] video event: canplay', {
        readyState: video.readyState,
        paused: video.paused,
        currentTime: video.currentTime
      })
    }

    const onTimeUpdate = () => {
      console.log('[videoPlayback] video event: timeupdate', {
        currentTime: video.currentTime,
        readyState: video.readyState
      })
    }

    const timeoutId = window.setTimeout(() => {
      cleanup()
      console.warn('[videoPlayback] waitForPlaying timeout', {
        timeoutMs,
        readyState: video.readyState,
        networkState: video.networkState,
        paused: video.paused,
        currentTime: video.currentTime,
        videoWidth: video.videoWidth,
        videoHeight: video.videoHeight,
        srcObjectTracks: video.srcObject?.getTracks?.().map(track => ({
          kind: track.kind,
          readyState: track.readyState,
          enabled: track.enabled,
          muted: track.muted
        })) || []
      })
      reject(new Error('播放超时'))
    }, timeoutMs)

    const onPlaying = () => {
      cleanup()
      console.log('[videoPlayback] video element emitted playing')
      resolve()
    }

    const onError = () => {
      cleanup()
      console.error('[videoPlayback] video element emitted error', {
        error: video.error,
        readyState: video.readyState,
        networkState: video.networkState
      })
      reject(new Error('视频元素播放失败'))
    }

    const cleanup = () => {
      window.clearTimeout(timeoutId)
      video.removeEventListener('playing', onPlaying)
      video.removeEventListener('error', onError)
      video.removeEventListener('loadedmetadata', onLoadedMetadata)
      video.removeEventListener('loadeddata', onLoadedData)
      video.removeEventListener('canplay', onCanPlay)
      video.removeEventListener('timeupdate', onTimeUpdate)
    }

    video.addEventListener('playing', onPlaying, { once: true })
    video.addEventListener('error', onError, { once: true })
    video.addEventListener('loadedmetadata', onLoadedMetadata)
    video.addEventListener('loadeddata', onLoadedData)
    video.addEventListener('canplay', onCanPlay)
    video.addEventListener('timeupdate', onTimeUpdate)
  })
}

export const createWebRtcSession = async (video, url, options = {}) => {
  const timeoutMs = options.timeoutMs || DEFAULT_WEBRTC_TIMEOUT
  const normalizedUrl = ensureAbsoluteUrl(url)
  const peerConnection = new RTCPeerConnection(options.rtcConfig || undefined)
  let sessionUrl = normalizedUrl

  const cleanupFailedSession = () => {
    if (video.srcObject) {
      const stream = video.srcObject
      video.srcObject = null
      stream.getTracks?.().forEach(track => track.stop())
    }
    peerConnection.close()
  }

  try {

  console.log('[videoPlayback] createWebRtcSession start', {
    url: normalizedUrl,
    timeoutMs
  })

  peerConnection.oniceconnectionstatechange = () => {
    console.log('[videoPlayback] iceConnectionState change', peerConnection.iceConnectionState)
  }

  peerConnection.onconnectionstatechange = () => {
    console.log('[videoPlayback] connectionState change', peerConnection.connectionState)
  }

  peerConnection.onicegatheringstatechange = () => {
    console.log('[videoPlayback] iceGatheringState change', peerConnection.iceGatheringState)
  }

  peerConnection.addTransceiver('video', { direction: 'recvonly' })
  peerConnection.ontrack = (event) => {
    const [stream] = event.streams || []
    console.log('[videoPlayback] ontrack received', {
      trackKind: event.track?.kind,
      trackReadyState: event.track?.readyState,
      trackMuted: event.track?.muted,
      streamCount: event.streams?.length || 0
    })
    event.track?.addEventListener('unmute', () => {
      console.log('[videoPlayback] remote track unmute', {
        kind: event.track?.kind,
        readyState: event.track?.readyState,
        muted: event.track?.muted
      })
    })
    event.track?.addEventListener('mute', () => {
      console.log('[videoPlayback] remote track mute', {
        kind: event.track?.kind,
        readyState: event.track?.readyState,
        muted: event.track?.muted
      })
    })
    event.track?.addEventListener('ended', () => {
      console.log('[videoPlayback] remote track ended', {
        kind: event.track?.kind,
        readyState: event.track?.readyState
      })
    })
    if (stream) {
      video.srcObject = stream
      console.log('[videoPlayback] assigned remote stream to video', {
        trackCount: stream.getTracks().length,
        active: stream.active
      })
    }
  }

  const offer = await peerConnection.createOffer()
  console.log('[videoPlayback] local offer created', {
    hasSdp: Boolean(offer?.sdp),
    type: offer?.type
  })
  await peerConnection.setLocalDescription(offer)
  console.log('[videoPlayback] local description set')

  await waitForIceCompletion(peerConnection)
  const localDescription = peerConnection.localDescription

  const response = await fetch(normalizedUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/sdp'
    },
    body: localDescription?.sdp || offer.sdp
  })

  console.log('[videoPlayback] signaling response received', {
    status: response.status,
    ok: response.ok,
    contentType: response.headers.get('content-type')
  })

  if (!response.ok) {
    peerConnection.close()
    throw new Error(`WebRTC 信令失败: ${response.status}`)
  }

  const locationHeader = response.headers.get('location')
  if (locationHeader) {
    sessionUrl = ensureAbsoluteUrl(locationHeader)
    console.log('[videoPlayback] WHEP session location received', { sessionUrl })
  }

  const answerSdp = await response.text()
  console.log('[videoPlayback] remote SDP received', {
    length: answerSdp?.length || 0
  })
  await peerConnection.setRemoteDescription({ type: 'answer', sdp: answerSdp })
  console.log('[videoPlayback] remote description set')

  const pendingCandidates = []
  let remoteDescriptionSet = true
  let tricklePromise = Promise.resolve()

  peerConnection.onicecandidate = ({ candidate }) => {
    console.log('[videoPlayback] local ICE candidate event', {
      hasCandidate: Boolean(candidate?.candidate),
      mid: candidate?.sdpMid,
      mLineIndex: candidate?.sdpMLineIndex,
      usernameFragment: candidate?.usernameFragment,
      complete: !candidate
    })

    if (!candidate) {
      return
    }

    pendingCandidates.push(candidate)
    if (!remoteDescriptionSet || !sessionUrl) {
      return
    }

    const batch = pendingCandidates.splice(0, pendingCandidates.length)
    const sdpFragment = buildSdpFragment(batch, batch[0]?.sdpMid || '0', batch[0]?.usernameFragment)

    tricklePromise = tricklePromise.then(async () => {
      console.log('[videoPlayback] sending WHEP trickle candidates', {
        sessionUrl,
        candidateCount: batch.length
      })
      const patchResponse = await fetch(sessionUrl, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/trickle-ice-sdpfrag',
          'If-Match': '*'
        },
        body: sdpFragment
      })

      console.log('[videoPlayback] WHEP trickle response', {
        status: patchResponse.status,
        ok: patchResponse.ok
      })

      if (!patchResponse.ok) {
        throw new Error(`WebRTC ICE 回传失败: ${patchResponse.status}`)
      }
    }).catch((error) => {
      console.error('[videoPlayback] WHEP trickle failed', error)
      throw error
    })
  }

  await waitForPlaying(video, timeoutMs)
  await tricklePromise
  console.log('[videoPlayback] WebRTC playback confirmed')

  return {
    kind: 'webrtc',
    peerConnection,
    destroy() {
      console.log('[videoPlayback] destroy WebRTC session')
      if (video.srcObject) {
        const stream = video.srcObject
        video.srcObject = null
        stream.getTracks?.().forEach(track => track.stop())
      }
      peerConnection.close()
    }
  }
  } catch (error) {
    cleanupFailedSession()
    throw error
  }
}

export const destroyPlaybackSession = (session, video) => {
  if (session?.destroy) {
    session.destroy()
  }
  if (video?.srcObject) {
    const stream = video.srcObject
    video.srcObject = null
    stream.getTracks?.().forEach(track => track.stop())
  }
}
