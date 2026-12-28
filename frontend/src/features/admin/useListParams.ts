import { useListParams as useParams } from '../materials/useListParams'
export function useListParams() {
  const { params, page, update } = useParams()
  return {
    get: (name: string) => params.get(name) ?? '',
    page,
    setFilter: (name: string, value: string) => update({ [name]: value }),
  }
}
