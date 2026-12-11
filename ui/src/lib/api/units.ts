import { tableFromIPC } from '@uwdata/flechette'
import camelcaseKeys from 'camelcase-keys'

import { API_URL } from '#lib/env.js'
import { captureException } from '#lib/util/log.js'
import { extractYearRemovedStats } from '#lib/util/stats.js'
import { encodeURL } from './request'

export const fetchUnitDetails = async (layer: string, id: string | number) => {
	const url = `${API_URL}/units/${layer}/${id}`

	try {
		const response = await fetch(url)
		if (response.status !== 200) {
			throw new Error(`Failed request to ${url}: ${response.statusText}`)
		}

		const rawData = await response.json()

		const { removedDamsByYear, removedSmallBarriersByYear, bbox, ...data } = camelcaseKeys(rawData)

		const removedBarriersByYear = extractYearRemovedStats(
			removedDamsByYear,
			removedSmallBarriersByYear
		)

		return {
			...data,
			bbox: bbox ? bbox.split(',').map(parseFloat) : null,
			removedBarriersByYear
		}
	} catch (err) {
		captureException(err as Error | string)

		throw err
	}
}

export const searchUnits = async (layers: string[], query: string) => {
	try {
		const url = encodeURL(`${API_URL}/units/search`, { layer: layers, query })
		const response = await fetch(url)
		if (response.status !== 200) {
			throw new Error(`Failed request to ${url}: ${response.statusText}`)
		}

		const bytes = new Uint8Array(await response.arrayBuffer())
		const data = await tableFromIPC(bytes)

		return {
			results: data.toArray().map((row) => camelcaseKeys(row)),
			remaining: parseInt(data.schema?.metadata?.get('estimated_total') || '0', 10) - data.numRows
		}
	} catch (err) {
		captureException(err as Error | string)

		throw err
	}
}

export const fetchUnitList = async (layer: string, ids: string[]) => {
	try {
		const url = encodeURL(`${API_URL}/units/${layer}`, { id: ids.join(',') })
		const response = await fetch(url)
		if (response.status !== 200) {
			throw new Error(`Failed request to ${url}: ${response.statusText}`)
		}

		const bytes = new Uint8Array(await response.arrayBuffer())
		const data = await tableFromIPC(bytes)

		return data.toArray().map((row) => camelcaseKeys(row))
	} catch (err) {
		captureException(err as Error | string)

		throw err
	}
}
