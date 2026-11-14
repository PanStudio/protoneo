import { describe, expect, it } from 'vitest'
import type { Casting, Seat } from '../api'
import { castLine, seatPlaces, whereLine } from './estimate'

const seat = (roleId: string, locality: string, node: string): Seat => ({
  roleId, displayRole: roleId, capabilities: [], modelKey: roleId, route: `${node}/m`, family: 'f', node, thinking: false, locality,
})
const cast = (after: Seat[]): Casting => ({
  programId: 'p', lineup: 'l', seats: [seat('technical', 'local', 'gpu'), seat('novelty', 'local', 'edge')], panelFamilies: ['f'], minModelFamilies: 1, warnings: [], after,
})

describe('seatPlaces', () => {
  it('counts the cloud report writer, so a local panel does not promise the paper stays home', () => {
    const places = seatPlaces(cast([seat('report_writer', 'cloud', 'cloud')]))
    expect(places.cloud.map((s) => s.roleId)).toEqual(['report_writer'])
    expect(whereLine(places)).toBe('2 seats run on your own nodes (gpu and edge), 1 in the cloud.')
  })

  it('says nothing leaves when every seat, writer too, is local', () => {
    expect(whereLine(seatPlaces(cast([seat('report_writer', 'local', 'gpu')])))).toBe('All 3 seats run on your own nodes (gpu and edge). Nothing goes to a cloud model.')
  })
})

describe('castLine', () => {
  it('counts panelists as the review page does and names the seats that do not score', () => {
    const scoring = (s: Seat): Seat => ({ ...s, capabilities: ['respond', 'assess'] })
    const c = cast([{ ...seat('report_writer', 'cloud', 'cloud'), displayRole: 'Report writer' }])
    c.seats = [...c.seats.map(scoring), { ...seat('synthesizer', 'local', 'gpu'), displayRole: 'Synthesizer', capabilities: ['synthesize'] }]
    expect(castLine(c)).toEqual({ who: '2 panelists, a synthesizer and a report writer', where: '3 local, 1 cloud' })
  })
})
